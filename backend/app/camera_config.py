import os
import sys
from pathlib import Path


_CONFIG_DIR = Path(os.getenv("CAMERA_CONFIG_DIR", Path(__file__).resolve().parents[2] / "config"))
sys.path.insert(0, str(_CONFIG_DIR))

from camera_manifest import camera_password, camera_username, control_api_password, device_management_password, device_management_username, load_cameras, media_auth_callback_password, nvr_control_password, stream_control_password  # noqa: E402


def camera_by_id(device_id: str):
    normalized = device_id.upper()
    return next((camera for camera in load_cameras() if camera["device_id"] == normalized), None)


def stream_settings(device_id: str):
    camera = camera_by_id(device_id)
    return camera["stream"] if camera else None
