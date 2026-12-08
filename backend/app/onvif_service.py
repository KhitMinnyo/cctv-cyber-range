import base64
import datetime
import hashlib
import hmac
import os
import socket
import threading
import time
import uuid
import xml.etree.ElementTree as StdET
from contextlib import asynccontextmanager
from urllib.parse import quote

from defusedxml import ElementTree as DefusedET
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse

from .camera_config import camera_password, camera_username, load_cameras
from .device_store import DeviceBehaviorStore
from .streaming import rtsp_statuses

SOAP = "http://www.w3.org/2003/05/soap-envelope"
WSA = "http://schemas.xmlsoap.org/ws/2004/08/addressing"
WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
WSU = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
DISCOVERY = "http://schemas.xmlsoap.org/ws/2005/04/discovery"
DEVICE = "http://www.onvif.org/ver10/device/wsdl"
MEDIA = "http://www.onvif.org/ver10/media/wsdl"
PTZ = "http://www.onvif.org/ver20/ptz/wsdl"
SCHEMA = "http://www.onvif.org/ver10/schema"
NETWORK = "http://www.onvif.org/ver10/network/wsdl"
GROUP = "239.255.255.250"
_ptz_lock = threading.Lock()
_ptz_state = {}
_DISCOVERY_STATE = {"ready": False}
_nonce_lock = threading.Lock()
_used_nonces = {}
device_store = DeviceBehaviorStore()


class SafeET:
    Element = StdET.Element
    SubElement = StdET.SubElement
    tostring = StdET.tostring
    fromstring = DefusedET.fromstring
    register_namespace = StdET.register_namespace

for prefix, namespace in (("s", SOAP), ("a", WSA), ("d", DISCOVERY), ("dn", NETWORK), ("tds", DEVICE), ("trt", MEDIA), ("tptz", PTZ), ("tt", SCHEMA)):
    SafeET.register_namespace(prefix, namespace)


def qname(namespace, name):
    return f"{{{namespace}}}{name}"


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def public_base():
    return os.getenv("ONVIF_PUBLIC_BASE_URL", "http://127.0.0.1:8081").rstrip("/")


def service_url(camera_id, service):
    return f"{public_base()}/{camera_id}/onvif/{service}_service"


def stream_uri(camera):
    base = os.getenv("RTSP_PUBLIC_BASE_URL", "rtsp://127.0.0.1:8554").rstrip("/")
    return f"{base}/{camera['stream']['path']}"


def camera_online_map():
    cameras = load_cameras()
    statuses = rtsp_statuses(camera["device_id"] for camera in cameras)
    available = {}
    for camera in cameras:
        state = device_store.get(camera["device_id"])
        rtsp_state = statuses[camera["device_id"]]
        media_available = rtsp_state in {"online", "not_configured"} or bool(state and not state["services"].get("rtsp", False))
        available[camera["device_id"]] = bool(state and state["connected"] and device_store.scenario_service_enabled(camera["device_id"], "onvif") and media_available)
    return available


def _find(element, namespace, name):
    return element.find(f".//{qname(namespace, name)}")


def _authorized(camera, root, request):
    username = camera_username(camera)
    password = camera_password(camera)
    authorization = request.headers.get("authorization", "")
    if authorization.startswith("Basic "):
        try:
            candidate_user, candidate_password = base64.b64decode(authorization[6:]).decode().split(":", 1)
        except (ValueError, UnicodeDecodeError):
            return False
        return hmac.compare_digest(candidate_user, username) and hmac.compare_digest(candidate_password, password)

    token = _find(root, WSSE, "UsernameToken")
    if token is None:
        return False
    user = _find(token, WSSE, "Username")
    supplied = _find(token, WSSE, "Password")
    nonce = _find(token, WSSE, "Nonce")
    created = _find(token, WSU, "Created")
    if user is None or supplied is None or user.text != username:
        return False
    password_type = supplied.attrib.get("Type", "")
    if not password_type.endswith("#PasswordDigest") or nonce is None or created is None or not nonce.text or not created.text:
        return False
    try:
        nonce_bytes = base64.b64decode(nonce.text, validate=True)
        created_at = datetime.datetime.fromisoformat(created.text.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return False
    now = datetime.datetime.now(datetime.timezone.utc)
    if created_at.tzinfo is None or (now - created_at).total_seconds() > 300 or (created_at - now).total_seconds() > 60:
        return False
    nonce_key = hashlib.sha256(user.text.encode() + nonce_bytes).hexdigest()
    with _nonce_lock:
        cutoff = time.time() - 300
        for key, seen_at in list(_used_nonces.items()):
            if seen_at < cutoff:
                _used_nonces.pop(key, None)
        if nonce_key in _used_nonces:
            return False
        _used_nonces[nonce_key] = time.time()
    digest = base64.b64encode(hashlib.sha1(nonce_bytes + created.text.encode() + password.encode()).digest()).decode()
    return hmac.compare_digest(supplied.text or "", digest)


def _response(operation, namespace, build_body):
    envelope = SafeET.Element(qname(SOAP, "Envelope"))
    body = SafeET.SubElement(envelope, qname(SOAP, "Body"))
    result = SafeET.SubElement(body, qname(namespace, f"{operation}Response"))
    build_body(result)
    return SafeET.tostring(envelope, encoding="utf-8", xml_declaration=True)


def _device_response(camera, operation, behavior):
    def build(node):
        if operation == "GetDeviceInformation":
            values = {
                "Manufacturer": camera["manufacturer"],
                "Model": camera["model"],
                "FirmwareVersion": camera["firmware"],
                "SerialNumber": camera["device_id"],
                "HardwareId": camera["mac_address"],
            }
            for name, value in values.items():
                SafeET.SubElement(node, qname(DEVICE, name)).text = value
        elif operation == "GetCapabilities":
            capabilities = SafeET.SubElement(node, qname(DEVICE, "Capabilities"))
            sections = ["Device"]
            if behavior["services"].get("rtsp"):
                sections.append("Media")
            if camera.get("ptz"):
                sections.append("PTZ")
            for section in sections:
                item = SafeET.SubElement(capabilities, qname(SCHEMA, section))
                if section in {"Device", "Media", "PTZ"}:
                    xaddr = service_url(camera["device_id"], "device" if section == "Device" else "media" if section == "Media" else "ptz")
                    SafeET.SubElement(item, qname(SCHEMA, "XAddr")).text = xaddr
                if section == "Media":
                    caps = SafeET.SubElement(item, qname(SCHEMA, "StreamingCapabilities"))
                    SafeET.SubElement(caps, qname(SCHEMA, "RTPMulticast")).text = "false"
                    SafeET.SubElement(caps, qname(SCHEMA, "RTP_TCP")).text = "true"
                    SafeET.SubElement(caps, qname(SCHEMA, "RTP_RTSP_TCP")).text = "true"
        elif operation == "GetServices":
            services = ((DEVICE, "device"),)
            if behavior["services"].get("rtsp"):
                services += ((MEDIA, "media"),)
            if camera.get("ptz"):
                services += ((PTZ, "ptz"),)
            for namespace, service in services:
                entry = SafeET.SubElement(node, qname(DEVICE, "Service"))
                SafeET.SubElement(entry, qname(DEVICE, "Namespace")).text = namespace
                SafeET.SubElement(entry, qname(DEVICE, "XAddr")).text = service_url(camera["device_id"], service)
                version = SafeET.SubElement(entry, qname(DEVICE, "Version"))
                SafeET.SubElement(version, qname(DEVICE, "Major")).text = "2" if service == "ptz" else "1"
                SafeET.SubElement(version, qname(DEVICE, "Minor")).text = "0"
        elif operation == "GetSystemDateAndTime":
            import datetime

            now = datetime.datetime.fromisoformat(behavior["device_time"].replace("Z", "+00:00"))
            system = SafeET.SubElement(node, qname(DEVICE, "SystemDateAndTime"))
            SafeET.SubElement(system, qname(DEVICE, "DateTimeType")).text = "NTP"
            SafeET.SubElement(system, qname(DEVICE, "DaylightSavings")).text = "false"
            utc = SafeET.SubElement(system, qname(DEVICE, "UTCDateTime"))
            date = SafeET.SubElement(utc, qname(SCHEMA, "Date"))
            SafeET.SubElement(date, qname(SCHEMA, "Year")).text = str(now.year)
            SafeET.SubElement(date, qname(SCHEMA, "Month")).text = str(now.month)
            SafeET.SubElement(date, qname(SCHEMA, "Day")).text = str(now.day)
            clock = SafeET.SubElement(utc, qname(SCHEMA, "Time"))
            SafeET.SubElement(clock, qname(SCHEMA, "Hour")).text = str(now.hour)
            SafeET.SubElement(clock, qname(SCHEMA, "Minute")).text = str(now.minute)
            SafeET.SubElement(clock, qname(SCHEMA, "Second")).text = str(now.second)
        elif operation == "GetScopes":
            values = [
                "onvif://www.onvif.org/type/NetworkVideoTransmitter",
                f"onvif://www.onvif.org/name/{quote(camera['name'])}",
                f"onvif://www.onvif.org/location/{quote(camera['location'])}",
                "onvif://www.onvif.org/Profile/Streaming",
            ]
            for value in values:
                scope = SafeET.SubElement(node, qname(DEVICE, "Scopes"))
                SafeET.SubElement(scope, qname(SCHEMA, "ScopeDef")).text = "Fixed"
                SafeET.SubElement(scope, qname(SCHEMA, "ScopeItem")).text = value
        elif operation == "GetHostname":
            hostname = SafeET.SubElement(node, qname(DEVICE, "HostnameInformation"))
            SafeET.SubElement(hostname, qname(DEVICE, "Name")).text = camera.get("hostname", camera["device_id"].lower())

    return _response(operation, DEVICE, build)


def _media_response(camera, operation, request_root):
    stream = camera["stream"]

    def build(node):
        if operation == "GetProfiles":
            profile = SafeET.SubElement(node, qname(MEDIA, "Profiles"), {"token": "Profile_Main", "fixed": "true"})
            SafeET.SubElement(profile, qname(SCHEMA, "Name")).text = "Main Stream"
            source = SafeET.SubElement(profile, qname(SCHEMA, "VideoSourceConfiguration"), {"token": f"{camera['device_id']}_VideoSource"})
            SafeET.SubElement(source, qname(SCHEMA, "Name")).text = "Video Source"
            SafeET.SubElement(source, qname(SCHEMA, "UseCount")).text = "1"
            SafeET.SubElement(source, qname(SCHEMA, "SourceToken")).text = f"{camera['device_id']}_VideoSource"
            SafeET.SubElement(source, qname(SCHEMA, "Bounds"), {"x": "0", "y": "0", "width": str(stream["width"]), "height": str(stream["height"])})
            encoder = SafeET.SubElement(profile, qname(SCHEMA, "VideoEncoderConfiguration"), {"token": f"{camera['device_id']}_H264"})
            SafeET.SubElement(encoder, qname(SCHEMA, "Name")).text = "Main H264"
            SafeET.SubElement(encoder, qname(SCHEMA, "UseCount")).text = "1"
            SafeET.SubElement(encoder, qname(SCHEMA, "Encoding")).text = "H264"
            resolution = SafeET.SubElement(encoder, qname(SCHEMA, "Resolution"))
            SafeET.SubElement(resolution, qname(SCHEMA, "Width")).text = str(stream["width"])
            SafeET.SubElement(resolution, qname(SCHEMA, "Height")).text = str(stream["height"])
            rate = SafeET.SubElement(encoder, qname(SCHEMA, "RateControl"))
            SafeET.SubElement(rate, qname(SCHEMA, "FrameRateLimit")).text = str(stream["fps"])
            SafeET.SubElement(rate, qname(SCHEMA, "EncodingInterval")).text = "1"
            SafeET.SubElement(rate, qname(SCHEMA, "BitrateLimit")).text = "2048"
            SafeET.SubElement(encoder, qname(SCHEMA, "Quality")).text = "4"
            h264 = SafeET.SubElement(encoder, qname(SCHEMA, "H264"))
            SafeET.SubElement(h264, qname(SCHEMA, "GovLength")).text = str(stream["fps"] * 2)
            SafeET.SubElement(h264, qname(SCHEMA, "H264Profile")).text = "Baseline"
        elif operation == "GetStreamUri":
            token = _find(request_root, MEDIA, "ProfileToken")
            if token is not None and token.text not in (None, "Profile_Main"):
                raise HTTPException(status_code=400, detail="Unknown media profile token")
            setup = SafeET.SubElement(node, qname(MEDIA, "MediaUri"))
            SafeET.SubElement(setup, qname(SCHEMA, "Uri")).text = stream_uri(camera)
            SafeET.SubElement(setup, qname(SCHEMA, "InvalidAfterConnect")).text = "false"
            SafeET.SubElement(setup, qname(SCHEMA, "InvalidAfterReboot")).text = "false"
            SafeET.SubElement(setup, qname(SCHEMA, "Timeout")).text = "PT60S"
        elif operation == "GetVideoSources":
            source = SafeET.SubElement(node, qname(MEDIA, "VideoSources"), {"token": f"{camera['device_id']}_VideoSource"})
            SafeET.SubElement(source, qname(SCHEMA, "Framerate")).text = str(stream["fps"])
            bounds = SafeET.SubElement(source, qname(SCHEMA, "Resolution"))
            SafeET.SubElement(bounds, qname(SCHEMA, "Width")).text = str(stream["width"])
            SafeET.SubElement(bounds, qname(SCHEMA, "Height")).text = str(stream["height"])

    return _response(operation, MEDIA, build)


def _ptz_response(camera, operation, request_root):
    if not camera.get("ptz"):
        raise HTTPException(status_code=400, detail="PTZ is not supported by this camera profile")

    def build(node):
        key = camera["device_id"]
        with _ptz_lock:
            state = _ptz_state.setdefault(key, {"pan": 0.0, "tilt": 0.0, "zoom": 0.0, "vx": 0.0, "vy": 0.0, "vz": 0.0, "updated": time.monotonic()})
            now = time.monotonic()
            elapsed = min(now - state["updated"], 2.0)
            state["pan"] = max(-1.0, min(1.0, state["pan"] + state["vx"] * elapsed))
            state["tilt"] = max(-1.0, min(1.0, state["tilt"] + state["vy"] * elapsed))
            state["zoom"] = max(0.0, min(1.0, state["zoom"] + state["vz"] * elapsed))
            state["updated"] = now
            if operation == "ContinuousMove":
                pan = _find(request_root, SCHEMA, "PanTilt")
                zoom = _find(request_root, SCHEMA, "Zoom")
                state["vx"] = float(pan.attrib.get("x", "0")) if pan is not None else 0.0
                state["vy"] = float(pan.attrib.get("y", "0")) if pan is not None else 0.0
                state["vz"] = float(zoom.attrib.get("x", "0")) if zoom is not None else 0.0
            elif operation in {"Stop", "AbsoluteMove"}:
                state["vx"] = state["vy"] = state["vz"] = 0.0
                if operation == "AbsoluteMove":
                    position = _find(request_root, SCHEMA, "Position")
                    pan = _find(position, SCHEMA, "PanTilt") if position is not None else None
                    zoom = _find(position, SCHEMA, "Zoom") if position is not None else None
                    if pan is not None:
                        state["pan"] = max(-1.0, min(1.0, float(pan.attrib.get("x", "0"))))
                        state["tilt"] = max(-1.0, min(1.0, float(pan.attrib.get("y", "0"))))
                    if zoom is not None:
                        state["zoom"] = max(0.0, min(1.0, float(zoom.attrib.get("x", "0"))))
            if operation == "GetNodes":
                ptz_element = SafeET.SubElement(node, qname(SCHEMA, "PTZNode"), {"token": f"{camera['device_id']}_PTZNode"})
                SafeET.SubElement(ptz_element, qname(SCHEMA, "Name")).text = f"{camera['name']} PTZ"
                spaces = SafeET.SubElement(ptz_element, qname(SCHEMA, "SupportedPTZSpaces"))
                for space_name, uri, low, high, axis in (
                    ("ContinuousPanTiltVelocitySpace", "http://www.onvif.org/ver10/tptz/PanTiltSpaces/VelocityGenericSpace", -1, 1, ("XRange", "YRange")),
                    ("ContinuousZoomVelocitySpace", "http://www.onvif.org/ver10/tptz/ZoomSpaces/VelocityGenericSpace", -1, 1, ("XRange",)),
                    ("AbsolutePanTiltPositionSpace", "http://www.onvif.org/ver10/tptz/PanTiltSpaces/PositionGenericSpace", -1, 1, ("XRange", "YRange")),
                    ("AbsoluteZoomPositionSpace", "http://www.onvif.org/ver10/tptz/ZoomSpaces/PositionGenericSpace", 0, 1, ("XRange",)),
                ):
                    space = SafeET.SubElement(spaces, qname(SCHEMA, space_name))
                    SafeET.SubElement(space, qname(SCHEMA, "URI")).text = uri
                    for range_name in axis:
                        range_node = SafeET.SubElement(space, qname(SCHEMA, range_name))
                        SafeET.SubElement(range_node, qname(SCHEMA, "Min")).text = str(low)
                        SafeET.SubElement(range_node, qname(SCHEMA, "Max")).text = str(high)
            elif operation == "GetConfigurations":
                config = SafeET.SubElement(node, qname(SCHEMA, "PTZConfiguration"), {"token": f"{camera['device_id']}_PTZConfig"})
                SafeET.SubElement(config, qname(SCHEMA, "Name")).text = f"{camera['name']} PTZ Configuration"
                SafeET.SubElement(config, qname(SCHEMA, "UseCount")).text = "1"
                SafeET.SubElement(config, qname(SCHEMA, "NodeToken")).text = f"{camera['device_id']}_PTZNode"
                SafeET.SubElement(config, qname(SCHEMA, "DefaultAbsolutePantTiltPositionSpace")).text = "http://www.onvif.org/ver10/tptz/PanTiltSpaces/PositionGenericSpace"
                SafeET.SubElement(config, qname(SCHEMA, "DefaultAbsoluteZoomPositionSpace")).text = "http://www.onvif.org/ver10/tptz/ZoomSpaces/PositionGenericSpace"
                SafeET.SubElement(config, qname(SCHEMA, "DefaultContinuousPanTiltVelocitySpace")).text = "http://www.onvif.org/ver10/tptz/PanTiltSpaces/VelocityGenericSpace"
                SafeET.SubElement(config, qname(SCHEMA, "DefaultContinuousZoomVelocitySpace")).text = "http://www.onvif.org/ver10/tptz/ZoomSpaces/VelocityGenericSpace"
            elif operation == "GetStatus":
                status = SafeET.SubElement(node, qname(PTZ, "PTZStatus"))
                position = SafeET.SubElement(status, qname(SCHEMA, "Position"))
                SafeET.SubElement(position, qname(SCHEMA, "PanTilt"), {"x": str(state["pan"]), "y": str(state["tilt"]), "space": "http://www.onvif.org/ver10/tptz/PanTiltSpaces/PositionGenericSpace"})
                SafeET.SubElement(position, qname(SCHEMA, "Zoom"), {"x": str(state["zoom"]), "space": "http://www.onvif.org/ver10/tptz/ZoomSpaces/PositionGenericSpace"})
                move_status = SafeET.SubElement(status, qname(SCHEMA, "MoveStatus"))
                SafeET.SubElement(move_status, qname(SCHEMA, "PanTilt")).text = "MOVING" if state["vx"] or state["vy"] else "IDLE"
                SafeET.SubElement(move_status, qname(SCHEMA, "Zoom")).text = "MOVING" if state["vz"] else "IDLE"
                SafeET.SubElement(status, qname(SCHEMA, "UtcTime")).text = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    return _response(operation, PTZ, build)


async def handle_soap(camera_id: str, service: str, request: Request):
    camera = next((entry for entry in load_cameras() if entry["device_id"].lower() == camera_id.lower()), None)
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    behavior = device_store.get(camera["device_id"])
    if not behavior or behavior["status"] != "online" or not device_store.scenario_service_enabled(camera["device_id"], "onvif"):
        raise HTTPException(status_code=503, detail="ONVIF service is disabled or device is unavailable")
    if not camera_online_map().get(camera["device_id"], False):
        raise HTTPException(status_code=503, detail="Camera is offline")
    camera = dict(camera)
    camera.update({key: behavior["settings"][key] for key in ("hostname", "name", "manufacturer", "model", "firmware", "location")})
    camera["ptz"] = device_store.profile_definition(behavior["profile_id"])["ptz"]
    if service == "media" and not behavior["services"].get("rtsp", False):
        raise HTTPException(status_code=503, detail="Media service is disabled")
    body = await request.body()
    if len(body) > 1_000_000:
        raise HTTPException(status_code=413, detail="SOAP request too large")
    try:
        root = SafeET.fromstring(body)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Malformed SOAP XML") from exc
    if not _authorized(camera, root, request):
        raise HTTPException(status_code=401, detail="ONVIF authentication required", headers={"WWW-Authenticate": "Basic realm=onvif"})
    soap_body = root.find(qname(SOAP, "Body"))
    if soap_body is None or not list(soap_body):
        raise HTTPException(status_code=400, detail="SOAP Body is missing")
    operation_element = list(soap_body)[0]
    operation = local_name(operation_element.tag)
    if service == "device" and operation in {"GetDeviceInformation", "GetCapabilities", "GetServices", "GetSystemDateAndTime", "GetScopes", "GetHostname"}:
        payload = _device_response(camera, operation, behavior)
    elif service == "media" and operation in {"GetProfiles", "GetStreamUri", "GetVideoSources"}:
        payload = _media_response(camera, operation, root)
    elif service == "ptz" and operation in {"GetNodes", "GetConfigurations", "GetStatus", "ContinuousMove", "Stop", "AbsoluteMove"}:
        payload = _ptz_response(camera, operation, root)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported ONVIF operation: {operation}")
    return Response(payload, media_type="application/soap+xml; charset=utf-8")


def _discovery_response(probe: bytes):
    try:
        root = SafeET.fromstring(probe)
    except Exception:
        return None
    body = root.find(qname(SOAP, "Body"))
    header = root.find(qname(SOAP, "Header"))
    if body is None or not list(body):
        return None
    operation = local_name(list(body)[0].tag)
    if operation not in {"Probe", "Resolve"}:
        return None
    relates_to = header.find(qname(WSA, "MessageID")) if header is not None else None
    envelope = SafeET.Element(qname(SOAP, "Envelope"), {"xmlns:dn": NETWORK})
    soap_header = SafeET.SubElement(envelope, qname(SOAP, "Header"))
    SafeET.SubElement(soap_header, qname(WSA, "MessageID")).text = f"urn:uuid:{uuid.uuid4()}"
    if relates_to is not None:
        SafeET.SubElement(soap_header, qname(WSA, "RelatesTo")).text = relates_to.text
    SafeET.SubElement(soap_header, qname(WSA, "To")).text = "http://schemas.xmlsoap.org/ws/2004/08/addressing/role/anonymous"
    response_action = "ProbeMatches" if operation == "Probe" else "ResolveMatches"
    SafeET.SubElement(soap_header, qname(WSA, "Action")).text = f"{DISCOVERY}/{response_action}"
    response_body = SafeET.SubElement(envelope, qname(SOAP, "Body"))
    matches = SafeET.SubElement(response_body, qname(DISCOVERY, response_action))
    requested_types = _find(list(body)[0], DISCOVERY, "Types")
    if requested_types is not None and requested_types.text and "NetworkVideoTransmitter" not in requested_types.text:
        return SafeET.tostring(envelope, encoding="utf-8", xml_declaration=True)
    requested_scopes = _find(list(body)[0], DISCOVERY, "Scopes")
    scope_values = (requested_scopes.text or "").split() if requested_scopes is not None else []
    resolve_address = None
    if operation == "Resolve":
        target = _find(list(body)[0], WSA, "EndpointReference")
        target_address = _find(target, WSA, "Address") if target is not None else None
        resolve_address = target_address.text if target_address is not None else None
    online_cameras = camera_online_map()
    for camera in load_cameras():
        if not online_cameras.get(camera["device_id"], False):
            continue
        endpoint_uuid = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_DNS, camera['device_id'])}"
        camera_scopes = (
            "onvif://www.onvif.org/type/NetworkVideoTransmitter",
            f"onvif://www.onvif.org/name/{quote(camera['name'])}",
            f"onvif://www.onvif.org/location/{quote(camera['location'])}",
            "onvif://www.onvif.org/Profile/Streaming",
        )
        if operation == "Resolve" and resolve_address != endpoint_uuid:
            continue
        if scope_values and not all(any(scope in available for available in camera_scopes) for scope in scope_values):
            continue
        match = SafeET.SubElement(matches, qname(DISCOVERY, "ProbeMatch" if operation == "Probe" else "ResolveMatch"))
        endpoint = SafeET.SubElement(match, qname(WSA, "EndpointReference"))
        SafeET.SubElement(endpoint, qname(WSA, "Address")).text = endpoint_uuid
        SafeET.SubElement(match, qname(DISCOVERY, "Types")).text = "dn:NetworkVideoTransmitter"
        SafeET.SubElement(match, qname(DISCOVERY, "Scopes")).text = " ".join(camera_scopes)
        SafeET.SubElement(match, qname(DISCOVERY, "XAddrs")).text = service_url(camera["device_id"], "device")
        SafeET.SubElement(match, qname(DISCOVERY, "MetadataVersion")).text = "1"
    return SafeET.tostring(envelope, encoding="utf-8", xml_declaration=True)


def _discovery_worker(stop_event, port, interface):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", port))
        membership = socket.inet_aton(GROUP) + socket.inet_aton(interface)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
        _DISCOVERY_STATE["ready"] = True
        sock.settimeout(0.5)
        while not stop_event.is_set():
            try:
                payload, address = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break
            response = _discovery_response(payload)
            if response:
                try:
                    sock.sendto(response, address)
                except OSError:
                    continue
    finally:
        _DISCOVERY_STATE["ready"] = False
        sock.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop_event = threading.Event()
    discovery_thread = None
    if os.getenv("ONVIF_DISCOVERY_ENABLED", "false").lower() == "true":
        port = int(os.getenv("ONVIF_DISCOVERY_PORT", "3702"))
        interface = os.getenv("ONVIF_DISCOVERY_INTERFACE", "0.0.0.0")
        discovery_thread = threading.Thread(target=_discovery_worker, args=(stop_event, port, interface), daemon=True)
        discovery_thread.start()
    yield
    stop_event.set()
    if discovery_thread:
        discovery_thread.join(timeout=2)


app = FastAPI(title="CCTV Range ONVIF Emulator", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health():
    enabled = os.getenv("ONVIF_DISCOVERY_ENABLED", "false").lower() == "true"
    online = sum(camera_online_map().values())
    return {"status": "ok", "onvif_devices": online, "discovery_enabled": enabled, "discovery_ready": _DISCOVERY_STATE["ready"] if enabled else False}


@app.post("/{camera_id}/onvif/{service_name}")
async def soap_endpoint(camera_id: str, service_name: str, request: Request):
    if service_name not in {"device_service", "media_service", "ptz_service"}:
        raise HTTPException(status_code=404, detail="Unknown ONVIF service")
    service = service_name.removesuffix("_service")
    return await handle_soap(camera_id, service, request)


@app.get("/{camera_id}/onvif/{service_name}")
def wsdl_endpoint(camera_id: str, service_name: str):
    if not any(camera["device_id"].lower() == camera_id.lower() for camera in load_cameras()):
        raise HTTPException(status_code=404, detail="Camera not found")
    return PlainTextResponse("ONVIF SOAP endpoint; WSDL retrieval is not implemented.", status_code=501)
