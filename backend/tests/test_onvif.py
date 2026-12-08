import base64
import datetime
import hashlib
import os
import subprocess
import socket
import sys
import time
import uuid
from pathlib import Path
from urllib.request import urlopen

import pytest
from defusedxml import ElementTree as ET
from fastapi.testclient import TestClient

from app.camera_config import camera_by_id, camera_password, camera_username
from app import onvif_service
from app.onvif_service import app

SOAP = "http://www.w3.org/2003/05/soap-envelope"
WSA = "http://schemas.xmlsoap.org/ws/2004/08/addressing"
WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
WSU = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
DEVICE = "http://www.onvif.org/ver10/device/wsdl"
MEDIA = "http://www.onvif.org/ver10/media/wsdl"
SCHEMA = "http://www.onvif.org/ver10/schema"
DISCOVERY = "http://schemas.xmlsoap.org/ws/2005/04/discovery"
GROUP = "239.255.255.250"
MASTER = "onvif-test-master-secret-with-32-chars"
ROOT = Path(__file__).resolve().parents[2]


def digest_envelope(operation, username, password, inner=""):
    nonce = os.urandom(20)
    nonce_text = base64.b64encode(nonce).decode()
    created = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    digest = base64.b64encode(hashlib.sha1(nonce + created.encode() + password.encode()).digest()).decode()
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<s:Envelope xmlns:s="{SOAP}" xmlns:a="{WSA}" xmlns:wsse="{WSSE}" xmlns:wsu="{WSU}" xmlns:tds="{DEVICE}" xmlns:trt="{MEDIA}" xmlns:tptz="http://www.onvif.org/ver20/ptz/wsdl" xmlns:tt="{SCHEMA}">
  <s:Header><wsse:Security><wsse:UsernameToken><wsse:Username>{username}</wsse:Username><wsse:Password Type="{WSSE}#PasswordDigest">{digest}</wsse:Password><wsse:Nonce EncodingType="{WSSE}#Base64Binary">{nonce_text}</wsse:Nonce><wsu:Created>{created}</wsu:Created></wsse:UsernameToken></wsse:Security></s:Header>
  <s:Body>{inner}</s:Body>
</s:Envelope>'''


def post_soap(client, camera_id, service, operation, body_inner=""):
    camera = camera_by_id(camera_id)
    username = camera_username(camera)
    password = camera_password(camera, master=MASTER)
    prefix = {"device": "tds", "media": "trt", "ptz": "tptz"}[service]
    payload = digest_envelope(operation, username, password, body_inner or f"<{prefix}:{operation}/>")
    return client.post(f"/{camera_id}/onvif/{service}_service", content=payload, headers={"Content-Type": "application/soap+xml; charset=utf-8"})


def test_device_information_capabilities_profiles_and_stream_uri(monkeypatch):
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
    monkeypatch.setenv("RTSP_PUBLIC_BASE_URL", "rtsp://localhost:8554")
    monkeypatch.setenv("ONVIF_PUBLIC_BASE_URL", "http://localhost:8081")
    with TestClient(app) as client:
        info = post_soap(client, "CAM-01", "device", "GetDeviceInformation")
        assert info.status_code == 200
        root = ET.fromstring(info.content)
        assert root.find(f".//{{{DEVICE}}}Manufacturer").text == "Northstar Imaging"
        assert root.find(f".//{{{DEVICE}}}Model").text == "NS-IPC-4M"

        capabilities = post_soap(client, "CAM-01", "device", "GetCapabilities")
        assert capabilities.status_code == 200
        assert root is not None
        capability_root = ET.fromstring(capabilities.content)
        assert capability_root.find(f".//{{{SCHEMA}}}XAddr").text.endswith("/CAM-01/onvif/device_service")

        profiles = post_soap(client, "CAM-01", "media", "GetProfiles")
        assert profiles.status_code == 200
        profile_root = ET.fromstring(profiles.content)
        assert profile_root.find(f".//{{{MEDIA}}}Profiles").attrib["token"] == "Profile_Main"

        stream = post_soap(client, "CAM-01", "media", "GetStreamUri", "<trt:GetStreamUri><trt:ProfileToken>Profile_Main</trt:ProfileToken></trt:GetStreamUri>")
        assert stream.status_code == 200
        stream_root = ET.fromstring(stream.content)
        assert stream_root.find(f".//{{{SCHEMA}}}Uri").text == "rtsp://localhost:8554/cam-01/stream1"


def test_ptz_simulation_and_authentication(monkeypatch):
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
    with TestClient(app) as client:
        unsupported = post_soap(client, "CAM-01", "ptz", "GetStatus")
        assert unsupported.status_code == 400
        supported = post_soap(client, "CAM-02", "ptz", "GetStatus")
        assert supported.status_code == 200
        response = client.post("/CAM-02/onvif/device_service", content=f"<s:Envelope xmlns:s='{SOAP}'><s:Body><tds:GetDeviceInformation xmlns:tds='{DEVICE}'/></s:Body></s:Envelope>")
        assert response.status_code == 401
        camera = camera_by_id("CAM-02")
        password_text = f"<s:Envelope xmlns:s='{SOAP}' xmlns:wsse='{WSSE}' xmlns:tds='{DEVICE}'><s:Header><wsse:Security><wsse:UsernameToken><wsse:Username>{camera_username(camera)}</wsse:Username><wsse:Password Type='{WSSE}#PasswordText'>{camera_password(camera, master=MASTER)}</wsse:Password></wsse:UsernameToken></wsse:Security></s:Header><s:Body><tds:GetDeviceInformation/></s:Body></s:Envelope>"
        rejected_password_text = client.post("/CAM-02/onvif/device_service", content=password_text)
        assert rejected_password_text.status_code == 401


def test_onvif_device_returns_unavailable_when_rtsp_camera_is_offline(monkeypatch):
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
    monkeypatch.setattr(onvif_service, "rtsp_statuses", lambda device_ids: {device_id: "offline" for device_id in device_ids})
    with TestClient(app) as client:
        response = post_soap(client, "CAM-01", "device", "GetDeviceInformation")
    assert response.status_code == 503


def test_per_device_onvif_service_can_be_disabled_without_affecting_peer(monkeypatch):
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
    device_store = onvif_service.device_store
    device_store.set_services("CAM-01", {"onvif": False})
    try:
        with TestClient(app) as client:
            disabled = post_soap(client, "CAM-01", "device", "GetDeviceInformation")
            peer = post_soap(client, "CAM-02", "device", "GetDeviceInformation")
        assert disabled.status_code == 503
        assert peer.status_code == 200
    finally:
        device_store.set_services("CAM-01", {"onvif": True})


def test_disabling_rtsp_does_not_disable_independent_onvif_service(monkeypatch):
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
    device_store = onvif_service.device_store
    device_store.set_services("CAM-01", {"rtsp": False})
    try:
        with TestClient(app) as client:
            response = post_soap(client, "CAM-01", "device", "GetDeviceInformation")
            media = post_soap(client, "CAM-01", "media", "GetProfiles")
        assert response.status_code == 200
        assert media.status_code == 503
    finally:
        device_store.set_services("CAM-01", {"rtsp": True})


def test_onvif_hostname_reflects_persistent_device_configuration(monkeypatch):
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
    device_store = onvif_service.device_store
    original = device_store.get("CAM-01")["settings"]["hostname"]
    device_store.update_settings("CAM-01", {"hostname": "north-gate"})
    try:
        with TestClient(app) as client:
            response = post_soap(client, "CAM-01", "device", "GetHostname")
        assert response.status_code == 200
        root = ET.fromstring(response.content)
        assert root.find(f".//{{{DEVICE}}}Name").text == "north-gate"
    finally:
        device_store.update_settings("CAM-01", {"hostname": original})


def test_ws_discovery_probe_returns_all_camera_xaddrs(monkeypatch):
    port = available_udp_port()
    monkeypatch.setenv("ONVIF_DISCOVERY_ENABLED", "true")
    monkeypatch.setenv("ONVIF_DISCOVERY_PORT", str(port))
    monkeypatch.setenv("ONVIF_DISCOVERY_INTERFACE", "127.0.0.1")
    monkeypatch.setenv("ONVIF_PUBLIC_BASE_URL", "http://127.0.0.1:8081")
    probe_id = f"urn:uuid:{uuid.uuid4()}"
    probe = f'''<s:Envelope xmlns:s="{SOAP}" xmlns:a="{WSA}" xmlns:d="{DISCOVERY}" xmlns:dn="http://www.onvif.org/ver10/network/wsdl"><s:Header><a:MessageID>{probe_id}</a:MessageID><a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To><a:Action>{DISCOVERY}/Probe</a:Action></s:Header><s:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></s:Body></s:Envelope>'''.encode()
    with TestClient(app) as client:
        for _ in range(30):
            if client.get("/health").json()["discovery_ready"]:
                break
            time.sleep(0.05)
        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        receiver.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton("127.0.0.1"))
        receiver.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(2)
        try:
            receiver.sendto(probe, (GROUP, port))
            response, _ = receiver.recvfrom(65535)
        finally:
            receiver.close()
    result = ET.fromstring(response)
    matches = result.findall(f".//{{{DISCOVERY}}}ProbeMatch")
    assert len(matches) == 12
    xaddrs = [match.find(f"{{{DISCOVERY}}}XAddrs").text for match in matches]
    assert len(set(xaddrs)) == 12
    assert all("/onvif/device_service" in xaddr for xaddr in xaddrs)
    from wsdiscovery.message import parseSOAPMessage
    independent_result = parseSOAPMessage(response, ("127.0.0.1", port))
    assert len(independent_result.getProbeResolveMatches()) == 12

    with TestClient(app) as client:
        for _ in range(30):
            if client.get("/health").json()["discovery_ready"]:
                break
            time.sleep(0.05)
        target = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_DNS, 'CAM-03')}"
        resolve = f'''<s:Envelope xmlns:s="{SOAP}" xmlns:a="{WSA}" xmlns:d="{DISCOVERY}"><s:Header><a:MessageID>urn:uuid:{uuid.uuid4()}</a:MessageID><a:Action>{DISCOVERY}/Resolve</a:Action></s:Header><s:Body><d:Resolve><a:EndpointReference><a:Address>{target}</a:Address></a:EndpointReference></d:Resolve></s:Body></s:Envelope>'''.encode()
        resolve_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        resolve_socket.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton("127.0.0.1"))
        resolve_socket.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        resolve_socket.bind(("127.0.0.1", 0))
        resolve_socket.settimeout(2)
        try:
            resolve_socket.sendto(resolve, (GROUP, port))
            resolve_response, _ = resolve_socket.recvfrom(65535)
        finally:
            resolve_socket.close()
    resolved = ET.fromstring(resolve_response)
    resolve_match = resolved.find(f".//{{{DISCOVERY}}}ResolveMatch")
    assert resolve_match.find(f"{{{WSA}}}EndpointReference/{{{WSA}}}Address").text == target


def test_independent_onvif_zeep_client_reads_device_media_and_ptz():
    assert onvif_service.device_store.get("CAM-02")["services"]["rtsp"] is True
    port = available_tcp_port()
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT / "backend"), env.get("PYTHONPATH")])),
        "DEVICE_STATE_PATH": str(onvif_service.device_store.path),
        "RTSP_CREDENTIAL_MASTER": MASTER,
        "RTSP_PUBLIC_BASE_URL": "rtsp://127.0.0.1:8554",
        "ONVIF_PUBLIC_BASE_URL": f"http://127.0.0.1:{port}",
        "ONVIF_DISCOVERY_ENABLED": "false",
    })
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.onvif_service:app", "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urlopen(f"http://127.0.0.1:{port}/health", timeout=0.2).read()
                break
            except OSError:
                if server.poll() is not None:
                    pytest.fail("ONVIF service exited before becoming ready")
                time.sleep(0.1)
        else:
            pytest.fail("ONVIF service did not become ready")

        import onvif
        from onvif.client import ONVIFService, SERVICES

        camera = camera_by_id("CAM-02")
        username = camera_username(camera)
        password = camera_password(camera, master=MASTER)
        wsdl_dir = Path(onvif.__file__).resolve().parent.parent / "wsdl"

        def create_service(name, xaddr):
            definition = SERVICES[name]
            return ONVIFService(xaddr, username, password, str(wsdl_dir / definition["wsdl"]), True, False, binding_name=f"{{{definition['ns']}}}{definition['binding']}")

        device = create_service("devicemgmt", f"http://127.0.0.1:{port}/CAM-02/onvif/device_service")
        info = device.GetDeviceInformation()
        assert info.Manufacturer == camera["manufacturer"]
        capabilities = device.GetCapabilities({"Category": "All"})
        assert capabilities.Media is not None, f"device={onvif_service.device_store.get('CAM-02')} capabilities={capabilities}"
        assert capabilities.Media.XAddr.endswith("/CAM-02/onvif/media_service")

        media = create_service("media", capabilities.Media.XAddr)
        profiles = media.GetProfiles()
        assert profiles[0].token == "Profile_Main"
        uri = media.GetStreamUri({"StreamSetup": {"Stream": "RTP-Unicast", "Transport": {"Protocol": "RTSP"}}, "ProfileToken": profiles[0].token})
        assert uri.Uri == "rtsp://127.0.0.1:8554/cam-02/stream1"

        ptz = create_service("ptz", f"http://127.0.0.1:{port}/CAM-02/onvif/ptz_service")
        nodes = ptz.GetNodes()
        assert nodes[0].token == "CAM-02_PTZNode"
        configurations = ptz.GetConfigurations()
        assert configurations[0].token == "CAM-02_PTZConfig"
        ptz.ContinuousMove({"ProfileToken": profiles[0].token, "Velocity": {"PanTilt": {"x": 0.5, "y": 0.0}, "Zoom": {"x": 0.0}}, "Timeout": "PT1S"})
        time.sleep(0.1)
        status = ptz.GetStatus({"ProfileToken": profiles[0].token})
        assert 0 < status.Position.PanTilt.x <= 1
        ptz.Stop({"ProfileToken": profiles[0].token, "PanTilt": True, "Zoom": True})
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def available_udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def available_tcp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]
