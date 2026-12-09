from contextlib import asynccontextmanager
import re
import time
from typing import Optional
from urllib.error import HTTPError, URLError

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import SessionLocal, get_db, migrate_database
from .camera_config import camera_by_id, camera_username
from .device_models import DeviceCredentialsInput, DeviceProfileInput, DeviceRestartInput, DeviceServicesInput, SecurityScenarioActivationInput, SecurityScenarioDeviceInput
from .device_store import DeviceBehaviorStore
from .models import Device
from .network_client import router as network_router
from .nvr_client import nvr_camera_states, nvr_json, open_nvr
from .nvr_models import RecordingPolicyInput
from .seed import seed_devices
from .streaming import aggregate_rtsp_status, control_camera_stream, hls_url, onvif_status, onvif_url, proxy_hls, publisher_control_status, rtsp_compat_url, rtsp_control_status, rtsp_statuses, rtsp_url
from .stream_models import StreamConfiguration, StreamStatus
from .security_scenarios import SecurityScenarioEngine
from .lab_engine import LabEngine
from .video import mjpeg_stream


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate_database()
    with SessionLocal() as db:
        seed_devices(db)
    yield


app = FastAPI(title="CCTV Cyber Range API", version="0.1.0", lifespan=lifespan)
app.include_router(network_router)
device_store = DeviceBehaviorStore()
security_scenarios = SecurityScenarioEngine(device_store)
lab_engine = LabEngine(security_scenarios.scenarios, [device["device_id"] for device in device_store.list()])
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080", "http://127.0.0.1:8080"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health():
    with SessionLocal() as db:
        devices = db.scalars(select(Device).order_by(Device.device_id)).all()
    statuses = rtsp_statuses(device.device_id for device in devices)
    return {
        "status": "ok",
        "mode": "compatibility",
        "network_emulation": "not_implemented",
        "rtsp_status": aggregate_rtsp_status(statuses),
        "rtsp_control_api": rtsp_control_status(statuses),
        "publisher_control_api": publisher_control_status(),
        "rtsp_online": sum(status == "online" for status in statuses.values()),
        "rtsp_expected": len(devices),
        "onvif_status": onvif_status(),
        "security_scenarios_enabled": security_scenarios.runtime_enabled(),
    }


def serialize_device(device: Device, stream_status: str = "not_configured", onvif_state: str = "not_configured", control_state: str = "not_configured", recording_info=None):
    camera_config = camera_by_id(device.device_id)
    behavior = device_store.get(device.device_id)
    stream = camera_config["stream"] if camera_config else {}
    stream_config = StreamConfiguration.model_validate(stream) if stream else None
    profile = camera_config.get("profile", device.profile) if camera_config else device.profile
    camera_status = device.status if stream_status == "not_configured" else stream_status
    if behavior and behavior["status"] != "online":
        camera_status = "offline"
    onvif_device_state = "disabled" if behavior and not behavior["services"].get("onvif", False) else "offline" if behavior and behavior["status"] != "online" else onvif_state
    hls_state = stream_status if hls_url(device.device_id) else "not_configured"
    return {
        "id": device.device_id,
        "name": behavior["settings"]["name"] if behavior else camera_config["name"] if camera_config else device.name,
        "manufacturer": behavior["settings"]["manufacturer"] if behavior else camera_config["manufacturer"] if camera_config else device.manufacturer,
        "model": behavior["settings"]["model"] if behavior else camera_config["model"] if camera_config else device.model,
        "firmware": behavior["settings"]["firmware"] if behavior else camera_config["firmware"] if camera_config else device.firmware,
        "ip_address": camera_config["ip_address"] if camera_config else device.ip_address,
        "mac_address": camera_config["mac_address"] if camera_config else device.mac_address,
        "vlan": camera_config["vlan"] if camera_config else device.vlan,
        "location": behavior["settings"]["location"] if behavior else camera_config["location"] if camera_config else device.location,
        "profile": profile,
        "device_profile": behavior["profile_id"] if behavior else None,
        "device_profile_label": behavior["profile_label"] if behavior else None,
        "device_state": behavior["status"] if behavior else "not_configured",
        "device_services": behavior["services"] if behavior else {},
        "management_http_url": behavior["http_url"] if behavior else None,
        "management_https_url": behavior["https_url"] if behavior else None,
        "status": camera_status,
        "recording": device.recording,
        "recording_state": recording_info["state"] if recording_info else "not_configured",
        "recording_policy": recording_info["policy"]["mode"] if recording_info else None,
        "motion": device.motion,
        "stream_url": f"/api/cameras/{device.device_id}/mjpeg",
        "rtsp_url": rtsp_url(device.device_id),
        "rtsp_compat_url": rtsp_compat_url(device.device_id),
        "hls_url": hls_url(device.device_id),
        "onvif_xaddr": onvif_url(device.device_id),
        "onvif_status": onvif_device_state,
        "rtsp_status": stream_status,
        "stream_configuration": stream_config.model_dump() if stream_config else None,
        "stream_status": StreamStatus(rtsp=stream_status, hls=hls_state).model_dump(),
        "stream_control_available": control_state == "available",
        "rtsp_username": camera_username(camera_config) if camera_config else None,
        "rtsp_requires_auth": not bool(device_store.active_scenario(device.device_id, "anonymous-rtsp")),
        "stream_width": stream.get("width"),
        "stream_height": stream.get("height"),
        "stream_fps": stream.get("fps"),
    }


@app.get("/api/cameras")
def list_cameras(db: Session = Depends(get_db)):
    devices = db.scalars(select(Device).order_by(Device.device_id)).all()
    statuses = rtsp_statuses(device.device_id for device in devices)
    onvif_state = onvif_status()
    control_state = publisher_control_status()
    recording_states = nvr_camera_states() or {}
    return [serialize_device(device, statuses[device.device_id], onvif_state, control_state, recording_states.get(device.device_id)) for device in devices]


@app.get("/api/cameras/{device_id}")
def get_camera(device_id: str, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.device_id == device_id.upper()))
    if device is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    statuses = rtsp_statuses([device.device_id])
    recording_states = nvr_camera_states() or {}
    return serialize_device(device, statuses[device.device_id], onvif_status(), publisher_control_status(), recording_states.get(device.device_id))


@app.post("/api/cameras/{device_id}/stream/{action}")
def camera_stream_action(device_id: str, action: str, request: Request, db: Session = Depends(get_db)):
    if request.headers.get("origin") not in {"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080", "http://127.0.0.1:8080"}:
        raise HTTPException(status_code=403, detail="Stream lifecycle actions require a trusted local dashboard origin")
    device = db.scalar(select(Device).where(Device.device_id == device_id.upper()))
    if device is None or camera_by_id(device_id) is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    if action not in {"start", "stop"}:
        raise HTTPException(status_code=404, detail="Unknown stream action")
    try:
        return control_camera_stream(device.device_id, action)
    except HTTPError as exc:
        code = 404 if exc.code == 404 else 502
        raise HTTPException(status_code=code, detail="Stream controller rejected the request") from exc
    except (URLError, OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Stream controller is unavailable") from exc


@app.get("/api/cameras/{device_id}/mjpeg")
def camera_stream(device_id: str, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.device_id == device_id.upper()))
    if device is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    if device.status != "online":
        raise HTTPException(status_code=503, detail="Camera is offline")
    return StreamingResponse(mjpeg_stream(device.device_id, device.location), media_type="multipart/x-mixed-replace; boundary=frame")


@app.get("/api/cameras/{device_id}/hls/{resource:path}")
def camera_hls(device_id: str, resource: str, request: Request, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.device_id == device_id.upper()))
    camera = camera_by_id(device_id)
    if device is None or camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    status = rtsp_statuses([device.device_id])[device.device_id]
    if status != "online":
        raise HTTPException(status_code=503, detail=f"RTSP stream is {status}")
    try:
        payload, content_type = proxy_hls(camera, resource, request.url.query)
    except HTTPError as exc:
        code = 503 if exc.code in {401, 404, 503} else 502
        raise HTTPException(status_code=code, detail="MediaMTX HLS resource is unavailable") from exc
    except (URLError, OSError, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail="MediaMTX HLS service is unavailable") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid HLS resource path") from exc
    return Response(payload, headers={"Content-Type": content_type, "Cache-Control": "no-store"})


def nvr_error(exc):
    if isinstance(exc, HTTPException):
        raise exc
    if getattr(exc, "code", None) == 404:
        raise HTTPException(status_code=404, detail="NVR resource not found") from exc
    if getattr(exc, "code", None) in {400, 422}:
        raise HTTPException(status_code=exc.code, detail="NVR rejected the request") from exc
    if isinstance(exc, (OSError, RuntimeError, ValueError)):
        raise HTTPException(status_code=503, detail="NVR service is unavailable") from exc
    raise HTTPException(status_code=502, detail="NVR service request failed") from exc


def _trusted_dashboard(request: Request):
    if request.headers.get("origin") not in {"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080", "http://127.0.0.1:8080"}:
        raise HTTPException(status_code=403, detail="Device changes require a trusted local dashboard origin")


def _device_or_404(device_id: str):
    device = device_store.get(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


def _rtsp_lifecycle(device_id: str, enabled: bool):
    if not camera_by_id(device_id):
        return
    try:
        control_camera_stream(device_id, "start" if enabled else "stop")
    except HTTPError as exc:
        raise HTTPException(status_code=502, detail="Stream publisher rejected the device lifecycle change") from exc
    except (URLError, OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Stream publisher is unavailable") from exc


def _finish_device_restart(device_id: str, delay: int):
    time.sleep(delay)
    device = device_store.get(device_id)
    if device and device["connected"] and device["services"].get("rtsp") and camera_by_id(device_id):
        try:
            control_camera_stream(device_id, "start")
        except (HTTPError, URLError, OSError, RuntimeError):
            device_store.add_event(device_id, "rtsp_restart_failed", {})


def _device_error(exc):
    if isinstance(exc, KeyError):
        raise HTTPException(status_code=404, detail="Device not found") from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    raise HTTPException(status_code=500, detail="Device behavior operation failed") from exc


@app.get("/api/nvr/status")
def nvr_status():
    try:
        return nvr_json("/status")
    except Exception as exc:
        nvr_error(exc)


@app.get("/api/nvr/storage")
def nvr_storage():
    try:
        return nvr_json("/storage")
    except Exception as exc:
        nvr_error(exc)


@app.get("/api/nvr/recordings")
def nvr_recordings(camera_id: Optional[str] = None, start: Optional[str] = None, end: Optional[str] = None, limit: int = 500):
    if camera_id and not camera_by_id(camera_id):
        raise HTTPException(status_code=404, detail="Camera not found")
    from urllib.parse import urlencode

    query = urlencode({key: value for key, value in {"camera_id": camera_id.upper() if camera_id else None, "start": start, "end": end, "limit": limit}.items() if value is not None})
    try:
        return nvr_json(f"/recordings?{query}")
    except Exception as exc:
        nvr_error(exc)


@app.get("/api/nvr/recordings/{recording_id}/media")
def nvr_recording_media(recording_id: str, request: Request):
    if not re.fullmatch(r"[0-9a-f]{32}", recording_id):
        raise HTTPException(status_code=404, detail="Recording not found")
    try:
        range_header = request.headers.get("range")
        response = open_nvr(f"/recordings/{recording_id}/media", extra_headers={"Range": range_header} if range_header else None)
    except Exception as exc:
        nvr_error(exc)

    def chunks():
        try:
            while chunk := response.read(64 * 1024):
                yield chunk
        finally:
            response.close()

    headers = {"Cache-Control": "no-store"}
    for name in ("Content-Length", "Content-Range", "Accept-Ranges", "ETag", "Last-Modified"):
        if response.headers.get(name):
            headers[name] = response.headers[name]
    return StreamingResponse(chunks(), status_code=response.status, media_type=response.headers.get_content_type(), headers=headers)


@app.put("/api/nvr/cameras/{device_id}/policy")
def nvr_update_policy(device_id: str, policy: RecordingPolicyInput, request: Request):
    if request.headers.get("origin") not in {"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080", "http://127.0.0.1:8080"}:
        raise HTTPException(status_code=403, detail="Recording policy changes require a trusted local dashboard origin")
    if not camera_by_id(device_id):
        raise HTTPException(status_code=404, detail="Camera not found")
    try:
        return nvr_json(f"/cameras/{device_id.upper()}/policy", "PUT", policy.model_dump())
    except Exception as exc:
        nvr_error(exc)


@app.get("/api/nvr/cameras/{device_id}/snapshot")
def nvr_camera_snapshot(device_id: str):
    if not camera_by_id(device_id):
        raise HTTPException(status_code=404, detail="Camera not found")
    try:
        with open_nvr(f"/cameras/{device_id.upper()}/snapshot") as response:
            return Response(response.read(), media_type=response.headers.get_content_type(), headers={"Cache-Control": "no-store"})
    except Exception as exc:
        nvr_error(exc)


@app.get("/api/devices")
def list_device_behaviors():
    return device_store.list()


@app.get("/api/devices/export")
def export_device_behaviors():
    return device_store.export_config()


@app.post("/api/devices/import")
def import_device_behaviors(document: dict, request: Request):
    _trusted_dashboard(request)
    previous = device_store.export_config()
    before = {device["device_id"]: device for device in previous["devices"]}
    changed_streams = []
    try:
        imported = device_store.import_config(document)
        after = {device["device_id"]: device for device in imported["devices"]}
        for device_id, old in before.items():
            if not camera_by_id(device_id):
                continue
            old_active = old["connected"] and old["services"].get("rtsp", False)
            new_active = after[device_id]["connected"] and after[device_id]["services"].get("rtsp", False)
            if old_active != new_active:
                _rtsp_lifecycle(device_id, new_active)
                changed_streams.append((device_id, old_active))
        return imported
    except Exception as exc:
        device_store.import_config(previous)
        for device_id, old_active in changed_streams:
            try:
                _rtsp_lifecycle(device_id, old_active)
            except HTTPException:
                pass
        if isinstance(exc, HTTPException):
            raise exc
        _device_error(exc)


@app.get("/api/devices/{device_id}")
def get_device_behavior(device_id: str):
    return _device_or_404(device_id)


@app.put("/api/devices/{device_id}/config")
def update_device_behavior_config(device_id: str, values: dict, request: Request):
    _trusted_dashboard(request)
    _device_or_404(device_id)
    try:
        return device_store.update_settings(device_id, values)
    except (KeyError, ValueError) as exc:
        _device_error(exc)


@app.put("/api/devices/{device_id}/credentials")
def update_device_behavior_credentials(device_id: str, values: DeviceCredentialsInput, request: Request):
    _trusted_dashboard(request)
    _device_or_404(device_id)
    try:
        return device_store.set_credentials(device_id, values.username, values.password)
    except (KeyError, ValueError) as exc:
        _device_error(exc)


@app.put("/api/devices/{device_id}/profile")
def update_device_behavior_profile(device_id: str, values: DeviceProfileInput, request: Request):
    _trusted_dashboard(request)
    current = _device_or_404(device_id)
    if values.profile_id not in device_store.profiles:
        raise HTTPException(status_code=422, detail="Unknown device profile")
    if (device_id.upper() == "NVR-01") != (values.profile_id == "dvr_nvr"):
        raise HTTPException(status_code=422, detail="DVR/NVR profile is reserved for NVR-01")
    target_services = device_store.profile_definition(values.profile_id)["services"]
    old_active = current["connected"] and current["services"].get("rtsp", False)
    new_active = current["connected"] and target_services.get("rtsp", False)
    if old_active != new_active:
        _rtsp_lifecycle(device_id.upper(), new_active)
    try:
        return device_store.change_profile(device_id, values.profile_id)
    except (KeyError, ValueError) as exc:
        _device_error(exc)


@app.put("/api/devices/{device_id}/services")
def update_device_behavior_services(device_id: str, values: DeviceServicesInput, request: Request):
    _trusted_dashboard(request)
    current = _device_or_404(device_id)
    try:
        device_store.validate_services(current["profile_id"], values.services)
    except ValueError as exc:
        _device_error(exc)
    if "rtsp" in values.services and values.services["rtsp"] != current["services"].get("rtsp") and current["connected"]:
        _rtsp_lifecycle(device_id.upper(), values.services["rtsp"])
    try:
        return device_store.set_services(device_id, values.services)
    except (KeyError, ValueError) as exc:
        _device_error(exc)


@app.post("/api/devices/{device_id}/network/disconnect")
def disconnect_device(device_id: str, request: Request):
    _trusted_dashboard(request)
    current = _device_or_404(device_id)
    if current["connected"] and current["services"].get("rtsp") and camera_by_id(device_id):
        _rtsp_lifecycle(device_id.upper(), False)
    return device_store.set_connected(device_id, False)


@app.post("/api/devices/{device_id}/network/connect")
def connect_device(device_id: str, request: Request):
    _trusted_dashboard(request)
    current = _device_or_404(device_id)
    if not current["connected"] and current["services"].get("rtsp") and camera_by_id(device_id):
        _rtsp_lifecycle(device_id.upper(), True)
    return device_store.set_connected(device_id, True)


@app.post("/api/devices/{device_id}/restart", status_code=202)
def restart_device(device_id: str, request: Request, background_tasks: BackgroundTasks, values: Optional[DeviceRestartInput] = None):
    _trusted_dashboard(request)
    current = _device_or_404(device_id)
    if current["status"] == "disconnected":
        raise HTTPException(status_code=409, detail="Reconnect the device before restarting it")
    duration = values.duration_seconds if values else 2
    if current["services"].get("rtsp") and camera_by_id(device_id):
        _rtsp_lifecycle(device_id.upper(), False)
    try:
        result = device_store.restart(device_id, duration)
    except (KeyError, ValueError) as exc:
        _device_error(exc)
    if current["services"].get("rtsp") and camera_by_id(device_id):
        background_tasks.add_task(_finish_device_restart, device_id.upper(), duration)
    return result


@app.get("/api/devices/{device_id}/events")
def read_device_events(device_id: str, after_id: int = 0, limit: int = 100):
    _device_or_404(device_id)
    return device_store.events(device_id, after_id, limit)


@app.get("/api/security/scenarios")
def list_security_scenarios(device_id: Optional[str] = None):
    if device_id:
        _device_or_404(device_id)
    return {"activation_enabled": security_scenarios.runtime_enabled(), "scenarios": security_scenarios.catalog(device_id)}


@app.post("/api/security/scenarios/{scenario_id}/activate")
def activate_security_scenario(scenario_id: str, values: SecurityScenarioActivationInput, request: Request):
    _trusted_dashboard(request)
    try:
        result = security_scenarios.activate(scenario_id, values.device_id, values.configuration)
        if scenario_id == "exposed-unnecessary-service" and values.configuration.get("service") == "rtsp":
            try:
                _rtsp_lifecycle(values.device_id.upper(), True)
            except HTTPException:
                security_scenarios.deactivate(scenario_id, values.device_id)
                raise
        return result
    except KeyError as exc:
        _device_error(exc)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except NotImplementedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/security/scenarios/{scenario_id}/deactivate")
def deactivate_security_scenario(scenario_id: str, values: SecurityScenarioDeviceInput, request: Request, background_tasks: BackgroundTasks):
    _trusted_dashboard(request)
    run = device_store.stored_active_scenario(values.device_id, scenario_id)
    if not run:
        raise HTTPException(status_code=404, detail="Active scenario not found")
    result = security_scenarios.deactivate(scenario_id, values.device_id)
    reset_rtsp = scenario_id == "anonymous-rtsp" or (scenario_id == "exposed-unnecessary-service" and run["configuration"].get("service") == "rtsp")
    if reset_rtsp:
        try:
            _rtsp_lifecycle(values.device_id.upper(), False)
            if scenario_id == "anonymous-rtsp":
                background_tasks.add_task(_finish_device_restart, values.device_id.upper(), 1)
        except HTTPException as exc:
            result["cleanup_warning"] = "Scenario authorization was reset, but the publisher could not be stopped"
            device_store.add_event(values.device_id, "scenario_publisher_cleanup_failed", {"scenario_id": scenario_id, "status_code": exc.status_code})
    return result


@app.post("/api/security/scenarios/{scenario_id}/verify")
def verify_security_scenario(scenario_id: str, values: SecurityScenarioDeviceInput, request: Request):
    _trusted_dashboard(request)
    _device_or_404(values.device_id)
    try:
        return security_scenarios.verify(scenario_id, values.device_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Security scenario not found") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/labs")
def list_labs():
    findings = device_store.findings(limit=500)
    labs = []
    for lab in lab_engine.labs:
        score = lab_engine.score(lab["lab_id"], findings)
        labs.append({**lab, "score": score})
    return {"scope": lab_engine.scope, "labs": labs}


@app.post("/api/labs/{lab_id}/reset")
def reset_lab(lab_id: str, request: Request, background_tasks: BackgroundTasks):
    _trusted_dashboard(request)
    try:
        targets = lab_engine.reset_targets(lab_id, device_store.active_scenarios())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Lab not found") from exc
    cleared = []
    for run in targets:
        values = SecurityScenarioDeviceInput(device_id=run["device_id"])
        deactivate_security_scenario(run["scenario_id"], values, request, background_tasks)
        cleared.append({"device_id": run["device_id"], "scenario_id": run["scenario_id"]})
    return {"lab_id": lab_id, "reset": cleared, "count": len(cleared)}


@app.get("/api/findings")
def list_security_findings(device_id: Optional[str] = None, status: Optional[str] = None, limit: int = 200):
    findings = device_store.findings(device_id, limit)
    if status:
        findings = [finding for finding in findings if finding["status"] == status]
    for finding in findings:
        scenario = security_scenarios.scenarios.get(finding["scenario_id"], {})
        finding["title"] = scenario.get("title", finding["scenario_id"])
        finding["description"] = scenario.get("description", "")
        finding["remediation"] = scenario.get("remediation", "")
    return findings


@app.get("/api/overview")
def overview(db: Session = Depends(get_db)):
    devices = db.scalars(select(Device)).all()
    statuses = rtsp_statuses(device.device_id for device in devices)
    recording_states = nvr_camera_states()
    rtsp_configured = any(status != "not_configured" for status in statuses.values())
    online = sum((statuses[device.device_id] if rtsp_configured else device.status) == "online" for device in devices)
    offline = sum((statuses[device.device_id] if rtsp_configured else device.status) == "offline" for device in devices)
    unknown = sum(statuses[device.device_id] == "unknown" for device in devices)
    return {
        "total_cameras": len(devices),
        "online_cameras": online,
        "offline_cameras": offline,
        "unknown_cameras": unknown,
        "rtsp_status": aggregate_rtsp_status(statuses),
        "recording_cameras": sum(item["state"] == "recording" for item in recording_states.values()) if recording_states is not None else None,
        "network_mode": "compatibility",
        "network_status": "dashboard-only",
        "active_labs": None,
        "vulnerable_profiles": sum(device.profile == "vulnerable" for device in devices),
        "security_findings": sum(finding["status"] == "verified" for finding in device_store.findings()),
    }
