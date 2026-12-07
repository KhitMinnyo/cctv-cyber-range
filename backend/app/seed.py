from sqlalchemy import select
from sqlalchemy.orm import Session

from .camera_config import load_cameras
from .models import Device


def default_cameras():
    return [{key: value for key, value in camera.items() if key not in {"stream", "ptz"}} | {"status": "online"} for camera in load_cameras()]


def seed_devices(db: Session):
    existing = set(db.scalars(select(Device.device_id)).all())
    for camera in default_cameras():
        if camera["device_id"] not in existing:
            db.add(Device(**camera))
    db.commit()
