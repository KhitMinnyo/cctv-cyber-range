import asyncio
import base64
from datetime import datetime
import hmac
import ipaddress
import json
import os
from pathlib import Path
import signal
import subprocess
from urllib.parse import quote

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .camera_config import camera_by_id, camera_password, camera_username, control_api_password, load_cameras, media_auth_callback_password
from .device_store import DeviceBehaviorStore


store = DeviceBehaviorStore()
app = FastAPI(title="CCTV Synthetic Device Behavior Service", version="0.1.0")


def _basic_credentials(request: Request):
    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Basic "):
        return None
    try:
        decoded = base64.b64decode(authorization[6:], validate=True).decode()
        return decoded.split(":", 1)
    except (ValueError, UnicodeDecodeError):
        return None


def media_auth_allowed(payload: dict) -> bool:
    action = payload.get("action")
    username = payload.get("user") or ""
    password = payload.get("password") or ""
    if action == "api":
        return hmac.compare_digest(username, "range-control") and hmac.compare_digest(password, control_api_password())
    if action not in {"read", "publish"}:
        return False
    paths = {camera["stream"]["path"]: camera for camera in load_cameras()}
    paths.update({camera["stream"]["compat_path"]: camera for camera in load_cameras()})
    camera = paths.get(payload.get("path", "").strip("/"))
    if not camera:
        return False
    device_id = camera["device_id"]
    device = store.get(device_id)
    if not device or device["status"] != "online" or not store.scenario_service_enabled(device_id, "rtsp"):
        return False
    if action == "publish":
        return hmac.compare_digest(username, camera_username(camera, "publisher")) and hmac.compare_digest(password, camera_password(camera, "publisher"))

    if username == camera_username(camera) and hmac.compare_digest(password, camera_password(camera, "viewer")):
        return True
    anonymous_scenario = store.active_scenario(device_id, "anonymous-rtsp")
    exposed_scenario = store.active_scenario(device_id, "exposed-unnecessary-service")
    if anonymous_scenario and not username and not password:
        return True
    return bool(exposed_scenario and exposed_scenario["configuration"].get("service") == "rtsp" and username == camera_username(camera) and hmac.compare_digest(password, camera_password(camera, "viewer")))


def _device_request(device_id: str, request: Request, require_auth=True, event_service=False):
    device = store.get(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    if device["status"] != "online":
        raise HTTPException(status_code=503, detail=f"Device is {device['status']}", headers={"Retry-After": "2"})

    profile = store.profile_definition(device["profile_id"])
    scheme = request.url.scheme
    service_name = "https" if scheme == "https" else "http"
    insecure_http = bool(store.active_scenario(device_id, "insecure-http-management"))
    if not store.scenario_service_enabled(device_id, service_name):
        raise HTTPException(status_code=503, detail=f"{service_name.upper()} management is disabled")
    if profile["http_policy"] == "https_only" and scheme != "https" and not insecure_http:
        raise HTTPException(status_code=426, detail="This profile requires HTTPS", headers={"Upgrade": "TLS/1.2"})
    if profile["http_policy"] == "http_only" and scheme == "https":
        raise HTTPException(status_code=400, detail="This profile does not implement HTTPS")
    if event_service and not store.scenario_service_enabled(device_id, "events"):
        raise HTTPException(status_code=404, detail="Event service is disabled")

    path = request.url.path.rsplit("/", 1)[-1]
    public_read = profile["anonymous_read"] and request.method == "GET" and path in {"", "info", "services", "health"}
    scenario_read = (
        request.method == "GET" and path == "config" and bool(store.active_scenario(device_id, "information-disclosure"))
        or request.method == "GET" and path == "info" and scheme == "http" and insecure_http
        or request.method == "GET" and path == "config" and device_id.upper() == "NVR-01" and bool(store.active_scenario(device_id, "insecure-nvr-configuration"))
    )
    weak_write = request.method == "PUT" and path == "config" and bool(store.active_scenario(device_id, "weak-device-configuration"))
    if require_auth and not public_read and not scenario_read and not weak_write:
        credentials = _basic_credentials(request)
        authenticated = bool(credentials and store.authenticate(device_id, credentials[0], credentials[1]))
        if credentials and not authenticated:
            default_credentials = store.active_scenario(device_id, "default-credentials")
            weak_credentials = store.active_scenario(device_id, "weak-authentication")
            authenticated = bool(
                (default_credentials and credentials == ["admin", "admin123"])
                or (weak_credentials and credentials == ["operator", "camera1"])
            )
        if not authenticated:
            raise HTTPException(status_code=401, detail="Device authentication required", headers={"WWW-Authenticate": f"Basic realm=synthetic-device-{device_id}"})
    return device


@app.middleware("http")
async def synthetic_service_banner(request: Request, call_next):
    parts = request.url.path.strip("/").split("/")
    if camera_id := os.getenv("RANGE_CAMERA_ID"):
        if parts[:2] != ["devices", camera_id]:
            return JSONResponse({"detail": "Not found"}, status_code=404)
    response = await call_next(request)
    if len(parts) >= 2 and parts[0] == "devices":
        device = store.get(parts[1])
        if device:
            profile = store.profile_definition(device["profile_id"])
            firmware = quote(device["settings"]["firmware"], safe=".-_")
            response.headers["Server"] = f"{profile['banner_family']}/{firmware} (synthetic)"
            response.headers["X-Device-Profile"] = device["profile_id"]
            response.headers["X-Device-State"] = device["status"]
    return response


@app.get("/health")
def health():
    devices = store.list()
    return {"status": "ok", "service": "device-emulator", "devices": len(devices), "online": sum(device["status"] == "online" for device in devices)}


@app.post("/internal/media-auth/{token}")
async def mediamtx_authentication_callback(token: str, request: Request):
    expected = media_auth_callback_password()
    if not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=404, detail="Not found")
    peer = request.client.host if request.client else ""
    try:
        address = ipaddress.ip_address(peer)
    except ValueError:
        raise HTTPException(status_code=403, detail="Internal authentication callback only") from None
    if not (address.is_private or address.is_loopback):
        raise HTTPException(status_code=403, detail="Internal authentication callback only")
    body = await request.body()
    if len(body) > 32_768:
        raise HTTPException(status_code=413, detail="Authentication request too large")
    try:
        payload = json.loads(body)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Malformed authentication request") from None
    return JSONResponse({"authenticated": True}) if media_auth_allowed(payload) else JSONResponse({"authenticated": False}, status_code=401)


@app.get("/devices/{device_id}")
@app.get("/devices/{device_id}/")
def root(device_id: str, request: Request):
    device = _device_request(device_id, request)
    return {"device_id": device["device_id"], "profile": device["profile_label"], "status": device["status"], "links": ["device/info", "device/config", "device/time", "services", "events"]}


@app.get("/devices/{device_id}/health")
def device_health(device_id: str, request: Request):
    device = _device_request(device_id, request)
    return {"device_id": device["device_id"], "status": device["status"], "connected": device["connected"], "services": device["services"], "updated_at": device["updated_at"]}


@app.get("/devices/{device_id}/device/info")
def device_information(device_id: str, request: Request):
    device = _device_request(device_id, request)
    settings = device["settings"]
    result = {
        "device_id": device["device_id"],
        "device_type": device["device_kind"],
        "profile_id": device["profile_id"],
        "profile": device["profile_label"],
        "status": device["status"],
        "manufacturer": settings["manufacturer"],
        "model": settings["model"],
        "firmware": settings["firmware"],
        "serial_number": device["device_id"],
        "hardware_id": settings.get("mac_address"),
        "network": {"ip_address": settings.get("ip_address"), "connected": device["connected"]},
        "capabilities": device["capabilities"],
        "synthetic_identity": True,
    }
    if device["device_kind"] == "nvr":
        result["channel_count"] = len(load_cameras())
    return result


@app.get("/devices/{device_id}/device/config")
def read_device_configuration(device_id: str, request: Request):
    device = _device_request(device_id, request)
    services = {service: store.scenario_service_enabled(device_id, service) for service in device["services"]}
    result = {"device_id": device["device_id"], "settings": device["settings"], "services": services, "updated_at": device["updated_at"]}
    if device["device_kind"] == "nvr":
        result["nvr"] = {
            "channel_count": len(load_cameras()),
            "recording_retention_days": int(os.getenv("NVR_RETENTION_DAYS", "14")),
            "recording_quota_bytes": int(os.getenv("NVR_MAX_STORAGE_BYTES", str(100 * 1024**3))),
            "recording_segment_seconds": int(os.getenv("NVR_SEGMENT_SECONDS", "60")),
        }
    return result


@app.put("/devices/{device_id}/device/config")
async def update_device_configuration(device_id: str, request: Request):
    _device_request(device_id, request)
    try:
        values = await request.json()
        if store.active_scenario(device_id, "weak-device-configuration") and set(values) - {"hostname", "ntp_server"}:
            raise ValueError("The active weak-configuration scenario only allows hostname/NTP changes")
        return store.update_settings(device_id, values)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/devices/{device_id}/device/time")
def read_device_time(device_id: str, request: Request):
    device = _device_request(device_id, request)
    return {"device_time": device["device_time"], "timezone": device["settings"]["timezone"], "ntp_server": device["settings"]["ntp_server"], "daylight_savings": device["settings"]["daylight_savings"]}


@app.put("/devices/{device_id}/device/time")
async def sync_device_time(device_id: str, request: Request):
    _device_request(device_id, request)
    try:
        payload = await request.json()
        device_time = datetime.fromisoformat(payload["device_time"].replace("Z", "+00:00"))
        if "ntp_server" in payload:
            store.validate_settings({"ntp_server": payload["ntp_server"]})
        device = store.sync_time(device_id, device_time)
        if "ntp_server" in payload:
            device = store.update_settings(device_id, {"ntp_server": payload["ntp_server"]})
        return {"device_id": device["device_id"], "device_time": device["device_time"], "ntp_server": device["settings"]["ntp_server"]}
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Provide a timezone-aware device_time and valid NTP host") from exc


@app.get("/devices/{device_id}/services")
def services(device_id: str, request: Request):
    device = _device_request(device_id, request)
    camera = camera_by_id(device_id)
    service_state = {service: store.scenario_service_enabled(device_id, service) for service in device["services"]}
    endpoints = {
        "http": device["http_url"] if service_state.get("http") else None,
        "https": device["https_url"] if service_state.get("https") else None,
        "rtsp": camera.get("stream", {}).get("path") if camera and service_state.get("rtsp") else None,
        "onvif": f"{os.getenv('ONVIF_PUBLIC_BASE_URL', 'http://localhost:8081')}/{device_id}/onvif/device_service" if camera and service_state.get("onvif") else None,
        "events": f"{device['http_url']}/events" if service_state.get("events") else None,
    }
    return {"device_id": device_id.upper(), "services": service_state, "endpoints": endpoints}


@app.post("/devices/{device_id}/device/restart", status_code=202)
async def restart_device(device_id: str, request: Request):
    _device_request(device_id, request)
    try:
        payload = await request.json()
    except ValueError:
        payload = {}
    try:
        return store.restart(device_id, payload.get("duration_seconds", 2))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/devices/{device_id}/events")
def event_log(device_id: str, request: Request, after_id: int = Query(default=0, ge=0), limit: int = Query(default=100, ge=1, le=500)):
    _device_request(device_id, request, event_service=True)
    events = store.events(device_id, after_id, limit)
    if events is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return events


@app.get("/devices/{device_id}/events/stream")
async def event_stream(device_id: str, request: Request, after_id: int = Query(default=0, ge=0)):
    _device_request(device_id, request, event_service=True)

    async def notifications():
        cursor = after_id
        while not await request.is_disconnected():
            for event in store.events(device_id, cursor, 100) or []:
                cursor = event["id"]
                yield f"id: {cursor}\nevent: {event['event_type']}\ndata: {json.dumps(event, separators=(',', ':'))}\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(notifications(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def ensure_certificate():
    certificate = Path(os.getenv("DEVICE_TLS_CERT", "/app/data/device-emulator.crt"))
    private_key = Path(os.getenv("DEVICE_TLS_KEY", "/app/data/device-emulator.key"))
    if certificate.is_file() and private_key.is_file():
        return certificate, private_key
    certificate.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650", "-keyout", str(private_key), "-out", str(certificate), "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
    )
    private_key.chmod(0o600)
    return certificate, private_key


async def serve():
    certificate, private_key = ensure_certificate()
    http_server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=int(os.getenv("DEVICE_HTTP_PORT", "8092")), lifespan="off", access_log=False, server_header=False))
    https_server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=int(os.getenv("DEVICE_HTTPS_PORT", "8443")), ssl_certfile=str(certificate), ssl_keyfile=str(private_key), lifespan="off", access_log=False, server_header=False))
    for server in (http_server, https_server):
        server.install_signal_handlers = lambda: None
    loop = asyncio.get_running_loop()
    stopped = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stopped.set)
    tasks = [asyncio.create_task(server.serve()) for server in (http_server, https_server)]
    try:
        while not stopped.is_set() and not any(task.done() for task in tasks):
            await asyncio.sleep(0.1)
    finally:
        http_server.should_exit = True
        https_server.should_exit = True
        await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(serve())
