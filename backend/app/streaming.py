import json
import os
from urllib.error import URLError
from urllib.request import urlopen


def rtsp_path(device_id: str) -> str:
    return f"{device_id.lower()}/stream1"


def rtsp_url(device_id: str):
    base_url = os.getenv("RTSP_PUBLIC_BASE_URL", "").rstrip("/")
    if not base_url:
        return None
    return f"{base_url}/{rtsp_path(device_id)}"


def rtsp_statuses(device_ids):
    api_url = os.getenv("MEDIAMTX_API_URL", "").rstrip("/")
    if not api_url:
        return {device_id: "not_configured" for device_id in device_ids}
    try:
        with urlopen(f"{api_url}/v3/paths/list", timeout=0.75) as response:
            paths = json.load(response).get("items", [])
    except (OSError, URLError, ValueError):
        return {device_id: "unknown" for device_id in device_ids}

    status_by_path = {path.get("name"): "online" if path.get("ready") else "offline" for path in paths}
    return {device_id: status_by_path.get(rtsp_path(device_id), "offline") for device_id in device_ids}
