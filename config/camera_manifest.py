import hashlib
import hmac
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from network_manifest import validate_camera_assignments


def manifest_path() -> Path:
    configured = os.getenv("CAMERA_MANIFEST")
    if configured:
        return Path(configured)
    return Path(__file__).with_name("cameras.json")


@lru_cache(maxsize=1)
def load_cameras():
    document = json.loads(manifest_path().read_text())
    cameras = document["cameras"]
    ids = [camera["device_id"] for camera in cameras]
    ips = [camera["ip_address"] for camera in cameras]
    macs = [camera["mac_address"] for camera in cameras]
    paths = [camera["stream"]["path"] for camera in cameras]
    if len(set(ids)) != len(ids) or len(set(ips)) != len(ips) or len(set(macs)) != len(macs) or len(set(paths)) != len(paths):
        raise ValueError("Camera IDs, IPs, MACs and stream paths must be unique")
    validate_camera_assignments(cameras)
    for camera in cameras:
        if not re.fullmatch(r"CAM-\d{2}", camera["device_id"]):
            raise ValueError(f"Invalid camera ID: {camera['device_id']}")
        stream = camera["stream"]
        if not 1 <= stream["fps"] <= 30 or not 160 <= stream["width"] <= 1920 or not 120 <= stream["height"] <= 1080:
            raise ValueError(f"Invalid stream dimensions or FPS for {camera['device_id']}")
        if camera["profile"] not in {"secure", "vulnerable"}:
            raise ValueError(f"Invalid security profile for {camera['device_id']}")
        number = camera["device_id"][-2:]
        camera["stream"]["compat_path"] = f"camera{number}/stream1"
    return cameras


def camera_username(camera: dict, purpose: str = "viewer") -> str:
    prefix = "publisher" if purpose == "publisher" else "viewer"
    return f"{prefix}-{camera['device_id'].lower()}"


def derive_password(master: str, identity: str, purpose: str) -> str:
    if not master:
        raise RuntimeError("RTSP_CREDENTIAL_MASTER must be configured")
    material = f"cctv-range:{identity}:{purpose}".encode()
    return hmac.new(master.encode(), material, hashlib.sha256).hexdigest()[:32]


def camera_password(camera: dict, purpose: str = "viewer", master: Optional[str] = None) -> str:
    master = master or os.getenv("RTSP_CREDENTIAL_MASTER", "")
    return derive_password(master, camera["device_id"], purpose)


def control_api_password(master: Optional[str] = None) -> str:
    master = master or os.getenv("RTSP_CREDENTIAL_MASTER", "")
    return derive_password(master, "mediamtx-control", "api")


def stream_control_password(master: Optional[str] = None) -> str:
    master = master or os.getenv("RTSP_CREDENTIAL_MASTER", "")
    return derive_password(master, "publisher-control", "api")


def nvr_control_password(master: Optional[str] = None) -> str:
    master = master or os.getenv("RTSP_CREDENTIAL_MASTER", "")
    return derive_password(master, "nvr-control", "api")


def device_management_username(device_id: str) -> str:
    return f"admin-{device_id.lower()}"


def device_management_password(device_id: str, master: Optional[str] = None) -> str:
    master = master or os.getenv("RTSP_CREDENTIAL_MASTER", "")
    return derive_password(master, device_id, "device-management")


def media_auth_callback_password(master: Optional[str] = None) -> str:
    master = master or os.getenv("RTSP_CREDENTIAL_MASTER", "")
    return derive_password(master, "mediamtx-auth", "callback")
