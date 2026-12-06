from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import SessionLocal, get_db, migrate_database
from .models import Device
from .seed import seed_devices
from .streaming import rtsp_statuses, rtsp_url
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
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "compatibility", "network_emulation": "not_implemented"}


def serialize_device(device: Device, stream_status: str = "not_configured"):
    return {
        "id": device.device_id,
        "name": device.name,
        "manufacturer": device.manufacturer,
        "model": device.model,
        "firmware": device.firmware,
        "ip_address": device.ip_address,
        "mac_address": device.mac_address,
        "vlan": device.vlan,
        "location": device.location,
        "profile": device.profile,
        "status": device.status,
        "recording": device.recording,
        "motion": device.motion,
        "stream_url": f"/api/cameras/{device.device_id}/mjpeg",
        "rtsp_url": rtsp_url(device.device_id),
        "rtsp_status": stream_status,
        "rtsp_requires_auth": device.profile == "secure",
    }


@app.get("/api/cameras")
def list_cameras(db: Session = Depends(get_db)):
    devices = db.scalars(select(Device).order_by(Device.device_id)).all()
    statuses = rtsp_statuses(device.device_id for device in devices)
    return [serialize_device(device, statuses[device.device_id]) for device in devices]


@app.get("/api/cameras/{device_id}")
def get_camera(device_id: str, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.device_id == device_id.upper()))
    if device is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    statuses = rtsp_statuses([device.device_id])
    return serialize_device(device, statuses[device.device_id])


@app.get("/api/cameras/{device_id}/mjpeg")
def camera_stream(device_id: str, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.device_id == device_id.upper()))
    if device is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    if device.status != "online":
        raise HTTPException(status_code=503, detail="Camera is offline")
    return StreamingResponse(mjpeg_stream(device.device_id, device.location), media_type="multipart/x-mixed-replace; boundary=frame")


@app.get("/api/overview")
def overview(db: Session = Depends(get_db)):
    devices = db.scalars(select(Device)).all()
    return {
        "total_cameras": len(devices),
        "online_cameras": sum(device.status == "online" for device in devices),
        "offline_cameras": sum(device.status != "online" for device in devices),
        "recording_cameras": sum(device.recording for device in devices),
        "network_mode": "compatibility",
        "network_status": "dashboard-only",
        "active_labs": None,
        "vulnerable_profiles": sum(device.profile == "vulnerable" for device in devices),
        "security_findings": None,
    }
