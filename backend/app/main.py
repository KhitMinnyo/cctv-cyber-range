from contextlib import asynccontextmanager
import os
from urllib.error import HTTPError, URLError

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import SessionLocal, get_db, migrate_database
from .camera_config import camera_by_id, camera_username
from .models import Device
from .seed import seed_devices
from .streaming import aggregate_rtsp_status, control_camera_stream, hls_url, onvif_status, onvif_url, proxy_hls, publisher_control_status, rtsp_compat_url, rtsp_control_status, rtsp_statuses, rtsp_url
from .stream_models import StreamConfiguration, StreamStatus
from .video import mjpeg_stream


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate_database()
    with SessionLocal() as db:
        seed_devices(db)
    yield


app = FastAPI(title="CCTV Cyber Range API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080", "http://127.0.0.1:8080"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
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
    }


def serialize_device(device: Device, stream_status: str = "not_configured", onvif_state: str = "not_configured", control_state: str = "not_configured"):
    camera_config = camera_by_id(device.device_id)
    stream = camera_config["stream"] if camera_config else {}
    stream_config = StreamConfiguration.model_validate(stream) if stream else None
    profile = camera_config.get("profile", device.profile) if camera_config else device.profile
    camera_status = device.status if stream_status == "not_configured" else stream_status
    hls_state = stream_status if hls_url(device.device_id) else "not_configured"
    return {
        "id": device.device_id,
        "name": camera_config["name"] if camera_config else device.name,
        "manufacturer": camera_config["manufacturer"] if camera_config else device.manufacturer,
        "model": camera_config["model"] if camera_config else device.model,
        "firmware": camera_config["firmware"] if camera_config else device.firmware,
        "ip_address": camera_config["ip_address"] if camera_config else device.ip_address,
        "mac_address": camera_config["mac_address"] if camera_config else device.mac_address,
        "vlan": camera_config["vlan"] if camera_config else device.vlan,
        "location": camera_config["location"] if camera_config else device.location,
        "profile": profile,
        "status": camera_status,
        "recording": device.recording,
        "motion": device.motion,
        "stream_url": f"/api/cameras/{device.device_id}/mjpeg",
        "rtsp_url": rtsp_url(device.device_id),
        "rtsp_compat_url": rtsp_compat_url(device.device_id),
        "hls_url": hls_url(device.device_id),
        "onvif_xaddr": onvif_url(device.device_id),
        "onvif_status": onvif_state,
        "rtsp_status": stream_status,
        "stream_configuration": stream_config.model_dump() if stream_config else None,
        "stream_status": StreamStatus(rtsp=stream_status, hls=hls_state).model_dump(),
        "stream_control_available": control_state == "available",
        "rtsp_username": camera_username(camera_config) if camera_config else None,
        "rtsp_requires_auth": not (profile == "vulnerable" and os.getenv("ENABLE_VULNERABLE_RTSP", "false").lower() == "true"),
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
    return [serialize_device(device, statuses[device.device_id], onvif_state, control_state) for device in devices]


@app.get("/api/cameras/{device_id}")
def get_camera(device_id: str, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.device_id == device_id.upper()))
    if device is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    statuses = rtsp_statuses([device.device_id])
    return serialize_device(device, statuses[device.device_id], onvif_status(), publisher_control_status())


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


@app.get("/api/overview")
def overview(db: Session = Depends(get_db)):
    devices = db.scalars(select(Device)).all()
    statuses = rtsp_statuses(device.device_id for device in devices)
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
        "recording_cameras": sum(device.recording for device in devices),
        "network_mode": "compatibility",
        "network_status": "dashboard-only",
        "active_labs": None,
        "vulnerable_profiles": sum(device.profile == "vulnerable" for device in devices),
        "security_findings": None,
    }
