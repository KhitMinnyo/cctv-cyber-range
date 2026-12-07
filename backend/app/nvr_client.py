import json
import os
from urllib.request import Request, urlopen

from .camera_config import nvr_control_password


def open_nvr(path: str, method="GET", payload=None, extra_headers=None):
    base = os.getenv("NVR_SERVICE_URL", "").rstrip("/")
    if not base:
        raise RuntimeError("NVR service is not configured")
    body = json.dumps(payload).encode() if payload is not None else None
    headers = {
        "X-NVR-Token": nvr_control_password(),
        **({"Content-Type": "application/json"} if body is not None else {}),
        **(extra_headers or {}),
    }
    request = Request(
        f"{base}/{path.lstrip('/')}",
        data=body,
        method=method,
        headers=headers,
    )
    return urlopen(request, timeout=10)


def nvr_json(path: str, method="GET", payload=None):
    with open_nvr(path, method, payload) as response:
        return json.load(response)


def nvr_camera_states():
    try:
        result = nvr_json("/status")
    except (OSError, RuntimeError, ValueError):
        return None
    return {item["camera_id"]: item for item in result.get("cameras", [])}
