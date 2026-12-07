import json
import os
import base64
import re
from pathlib import PurePosixPath
from urllib.error import URLError
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen

from .camera_config import camera_by_id, camera_password, camera_username, control_api_password, stream_control_password


def rtsp_path(device_id: str) -> str:
    camera = camera_by_id(device_id)
    return camera["stream"]["path"] if camera else f"{device_id.lower()}/stream1"


def rtsp_url(device_id: str):
    base_url = os.getenv("RTSP_PUBLIC_BASE_URL", "").rstrip("/")
    if not base_url:
        return None
    return f"{base_url}/{rtsp_path(device_id)}"


def rtsp_compat_url(device_id: str):
    camera = camera_by_id(device_id)
    base_url = os.getenv("RTSP_PUBLIC_BASE_URL", "").rstrip("/")
    if not camera or not base_url:
        return None
    return f"{base_url}/{camera['stream']['compat_path']}"


def hls_url(device_id: str):
    camera = camera_by_id(device_id)
    if not camera or not os.getenv("MEDIAMTX_HLS_URL"):
        return None
    return f"/api/cameras/{device_id}/hls/index.m3u8"


def proxy_hls(camera: dict, resource: str, query: str = ""):
    upstream_base = os.getenv("MEDIAMTX_HLS_URL", "").rstrip("/")
    if not upstream_base:
        raise RuntimeError("MediaMTX HLS is not configured")
    parts = PurePosixPath(resource).parts
    if not resource or "\\" in resource or any(part in {".", ".."} for part in parts):
        raise ValueError("Invalid HLS resource path")
    stream_path = camera["stream"]["path"]
    safe_query = urlencode([(key, value) for key, value in parse_qsl(query, keep_blank_values=True) if key == "session"])
    upstream_url = f"{upstream_base}/{stream_path}/{quote(resource, safe='/-_.')}"
    if safe_query:
        upstream_url += f"?{safe_query}"
    username = camera_username(camera)
    password = camera_password(camera)
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    request = Request(upstream_url, headers={"Authorization": f"Basic {token}"})
    with urlopen(request, timeout=5) as response:
        content_type = response.headers.get("Content-Type", "application/octet-stream")
        payload = response.read()
    if resource.endswith(".m3u8"):
        payload = rewrite_hls_playlist(payload.decode(), upstream_url, upstream_base, camera["device_id"]).encode()
        content_type = "application/vnd.apple.mpegurl"
    return payload, content_type


def rewrite_hls_playlist(playlist: str, current_url: str, upstream_base: str, device_id: str):
    camera = camera_by_id(device_id)
    if not camera:
        raise ValueError("Unknown camera")
    upstream_prefix = f"/{camera['stream']['path']}/"
    proxy_prefix = f"/api/cameras/{device_id}/hls/"
    upstream_host = urlsplit(upstream_base).netloc

    def rewrite(uri: str):
        resolved = urlsplit(urljoin(current_url, uri))
        if resolved.netloc != upstream_host or not resolved.path.startswith(upstream_prefix):
            return uri
        resource = resolved.path[len(upstream_prefix):]
        proxied = proxy_prefix + quote(resource, safe="/-_.")
        return f"{proxied}?{resolved.query}" if resolved.query else proxied

    lines = []
    for line in playlist.splitlines():
        if line.startswith("#"):
            line = re.sub(r'URI="([^"]+)"', lambda match: f'URI="{rewrite(match.group(1))}"', line)
        elif line.strip():
            line = rewrite(line.strip())
        lines.append(line)
    return "\n".join(lines) + "\n"


def onvif_url(device_id: str):
    if not camera_by_id(device_id):
        return None
    base_url = os.getenv("ONVIF_PUBLIC_BASE_URL", "").rstrip("/")
    return f"{base_url}/{device_id}/onvif/device_service" if base_url else None


def onvif_status():
    health_url = os.getenv("ONVIF_HEALTH_URL", "").rstrip("/")
    if not health_url:
        return "not_configured"
    try:
        with urlopen(health_url, timeout=0.5) as response:
            health = json.load(response)
    except (OSError, URLError, ValueError, RuntimeError):
        return "unavailable"
    if health.get("status") != "ok":
        return "unavailable"
    if health.get("discovery_enabled") and not health.get("discovery_ready"):
        return "degraded"
    return "online"


def rtsp_statuses(device_ids):
    device_ids = list(device_ids)
    api_url = os.getenv("MEDIAMTX_API_URL", "").rstrip("/")
    if not api_url:
        return {device_id: "not_configured" for device_id in device_ids}
    try:
        token = base64.b64encode(f"range-control:{control_api_password()}".encode()).decode()
        request = Request(f"{api_url}/v3/paths/list", headers={"Authorization": f"Basic {token}"})
        with urlopen(request, timeout=0.75) as response:
            paths = json.load(response).get("items", [])
    except (OSError, URLError, ValueError):
        return {device_id: "unknown" for device_id in device_ids}

    status_by_path = {path.get("name"): "online" if path.get("ready") else "offline" for path in paths}
    return {device_id: status_by_path.get(rtsp_path(device_id), "offline") for device_id in device_ids}


def aggregate_rtsp_status(statuses):
    values = list(statuses.values())
    if not values or all(status == "not_configured" for status in values):
        return "not_configured"
    if all(status == "online" for status in values):
        return "online"
    if any(status == "unknown" for status in values):
        return "unknown"
    if any(status == "online" for status in values):
        return "degraded"
    return "offline"


def rtsp_control_status(statuses):
    values = list(statuses.values())
    if not values or all(status == "not_configured" for status in values):
        return "not_configured"
    return "unavailable" if any(status == "unknown" for status in values) else "available"


def control_camera_stream(device_id: str, action: str):
    base_url = os.getenv("STREAM_CONTROL_URL", "").rstrip("/")
    if not base_url:
        raise RuntimeError("Stream control service is not configured")
    if action not in {"start", "stop"}:
        raise ValueError("Action must be start or stop")
    token = stream_control_password()
    request = Request(
        f"{base_url}/cameras/{quote(device_id.upper(), safe='')}/{action}",
        data=b"",
        headers={"Authorization": f"Bearer {token}"},
        method="POST",
    )
    with urlopen(request, timeout=4) as response:
        return json.load(response)


def publisher_control_status():
    base_url = os.getenv("STREAM_CONTROL_URL", "").rstrip("/")
    if not base_url:
        return "not_configured"
    try:
        with urlopen(f"{base_url}/health", timeout=0.5) as response:
            return "available" if json.load(response).get("status") == "ok" else "unavailable"
    except (OSError, URLError, ValueError):
        return "unavailable"
