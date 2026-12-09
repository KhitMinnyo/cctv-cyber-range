import hmac
import ipaddress
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile

from scenes import render_frame

CONFIG_DIR = Path(os.getenv("CAMERA_CONFIG_DIR", Path(__file__).resolve().parents[1] / "config"))
sys.path.insert(0, str(CONFIG_DIR))
from camera_manifest import camera_password, camera_username, load_cameras, stream_control_password  # noqa: E402

running = True

# Use local footage when available; procedural GIFs remain the fallback.
ASSET_BY_PATTERN = {
    "cctv_hallway": "entrance-01.mp4", "cctv_loading_bay": "loading-bay-01.mp4",
    "cctv_lobby": "entrance-02.mp4", "cctv_corridor": "indoor-01.mp4",
    "cctv_parking": "parking-01.mp4", "cctv_server_room": "indoor-02.mp4",
    "cctv_perimeter": "perimeter-01.mp4", "cctv_reception": "road-01.mp4",
    "cctv_warehouse": "extra-01.mp4", "cctv_retail": "extra-02.mp4",
    "cctv_stairwell": "indoor-02.mp4", "cctv_office": "road-02.mp4",
}


def source_path(camera: dict):
    filename = ASSET_BY_PATTERN.get(camera.get("stream", {}).get("pattern", ""))
    asset_dir = Path(os.getenv("CAMERA_ASSET_DIR", Path(__file__).resolve().parent / "assets"))
    asset = asset_dir / filename if filename else None
    if asset and asset.is_file() and asset.stat().st_size:
        return asset
    return scene_loop_path(camera)


def stop(_signum, _frame):
    global running
    running = False


def configured_cameras(cameras, offline_ids):
    offline = {camera_id.strip().upper() for camera_id in offline_ids.split(",") if camera_id.strip()}
    return [camera for camera in cameras if camera["device_id"] not in offline]


def ffmpeg_font_file():
    configured = os.getenv("CAMERA_FONT_FILE")
    candidates = [configured] if configured else []
    candidates.extend((
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ))
    return next((font for font in candidates if font and Path(font).is_file()), None)


def ffmpeg_command(camera: dict, ffmpeg: str, master: str, host: str, port: int, scene_path=None):
    stream = camera["stream"]
    username = camera_username(camera, "publisher")
    password = camera_password(camera, "publisher", master)
    url = f"rtsp://{username}:{password}@{host}:{port}/{stream['path']}"
    if scene_path is None:
        scene_path = source_path(camera)
    fps = int(stream["fps"])
    command = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-re", "-stream_loop", "-1"]
    if Path(scene_path).suffix.lower() == ".gif":
        command += ["-framerate", str(fps)]
    command += ["-i", str(scene_path), "-an", "-vf", f"scale={stream['width']}:{stream['height']}:force_original_aspect_ratio=decrease,pad={stream['width']}:{stream['height']}:(ow-iw)/2:(oh-ih)/2,fps={fps}", "-c:v", "libx264",
        "-preset", "ultrafast", "-tune", "zerolatency", "-threads", "1",
        "-g", str(fps * 2), "-pix_fmt", "yuv420p", "-f", "rtsp",
        "-rtsp_transport", "tcp", url,
    ]
    return command


def scene_loop_path(camera: dict):
    """Render a short, camera-specific animated loop to local temporary storage."""
    stream = camera["stream"]
    directory = Path(os.getenv("SCENE_CACHE_DIR", tempfile.gettempdir()))
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / f"{camera['device_id'].lower()}-scene.gif"
    if output.is_file() and output.stat().st_size > 0:
        return output
    frames = []
    fps = int(stream["fps"])
    count = fps * 2
    for frame_no in range(count):
        timestamp = float(frame_no) / fps
        frame = render_frame(camera, timestamp, stream["width"], stream["height"])
        frames.append(frame.quantize(colors=128))
    frames[0].save(output, save_all=True, append_images=frames[1:], duration=1000 // fps, loop=0, optimize=False)
    return output




class PublisherManager:
    def __init__(self, cameras, ffmpeg, master, host, port, offline_ids):
        self.cameras = {camera["device_id"]: camera for camera in cameras}
        self.ffmpeg = ffmpeg
        self.master = master
        self.host = host
        self.port = port
        self.enabled = set(self.cameras) - {cid.strip().upper() for cid in offline_ids.split(",") if cid.strip()}
        self.processes = {}
        self.started_at = {}
        self.retry_at = {}
        self.retry_delay = {}
        self.lock = threading.RLock()

    def start_camera(self, device_id):
        camera_id = device_id.upper()
        if camera_id not in self.cameras:
            raise KeyError(camera_id)
        with self.lock:
            self.enabled.add(camera_id)
            self.retry_at[camera_id] = 0
            process = self.processes.get(camera_id)
            if process is not None and process.poll() is None:
                return {"device_id": camera_id, "state": "publishing", "pid": process.pid}
            return self._start_process(camera_id)

    def stop_camera(self, device_id):
        camera_id = device_id.upper()
        if camera_id not in self.cameras:
            raise KeyError(camera_id)
        with self.lock:
            self.enabled.discard(camera_id)
            self.retry_at.pop(camera_id, None)
            process = self.processes.pop(camera_id, None)
            self.started_at.pop(camera_id, None)
        if process is not None and process.poll() is None:
            process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        return {"device_id": camera_id, "state": "stopped", "pid": None}

    def _start_process(self, camera_id):
        process = subprocess.Popen(ffmpeg_command(self.cameras[camera_id], self.ffmpeg, self.master, self.host, self.port))
        self.processes[camera_id] = process
        self.started_at[camera_id] = time.monotonic()
        self.retry_at.pop(camera_id, None)
        return {"device_id": camera_id, "state": "starting", "pid": process.pid}

    def status(self, device_id):
        camera_id = device_id.upper()
        if camera_id not in self.cameras:
            raise KeyError(camera_id)
        with self.lock:
            process = self.processes.get(camera_id)
            if camera_id not in self.enabled:
                state = "stopped"
            elif process is not None and process.poll() is None:
                state = "publishing"
            else:
                state = "restarting"
            return {"device_id": camera_id, "state": state, "pid": process.pid if process and process.poll() is None else None}

    def supervise(self):
        now = time.monotonic()
        with self.lock:
            for camera_id in tuple(self.enabled):
                process = self.processes.get(camera_id)
                if process is not None and process.poll() is None:
                    if now - self.started_at.get(camera_id, now) > 10:
                        self.retry_delay[camera_id] = 0.5
                    continue
                if process is not None:
                    runtime = now - self.started_at.get(camera_id, now)
                    delay = 0.5 if runtime > 10 else min(self.retry_delay.get(camera_id, 0.5) * 2, 8)
                    self.retry_delay[camera_id] = delay
                    self.retry_at[camera_id] = now + delay
                    self.processes.pop(camera_id, None)
                if now >= self.retry_at.get(camera_id, 0):
                    self._start_process(camera_id)

    def stop_all(self):
        for camera_id in tuple(self.enabled):
            self.stop_camera(camera_id)

    def health(self):
        states = [self.status(camera_id)["state"] for camera_id in self.cameras]
        return {"status": "ok", "cameras": len(states), "publishing": sum(state == "publishing" for state in states)}


def control_handler(manager, token):
    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status, payload):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self):
            try:
                address = ipaddress.ip_address(self.client_address[0])
                allowed = address.is_loopback or (address.version == 4 and address in ipaddress.ip_network("172.16.0.0/12"))
            except ValueError:
                return False
            supplied = self.headers.get("Authorization", "")
            return allowed and hmac.compare_digest(supplied, f"Bearer {token}")

        def do_GET(self):
            if self.path == "/health":
                self._reply(200, manager.health())
                return
            if not self._authorized():
                self._reply(401, {"detail": "Stream control authentication required"})
                return
            parts = self.path.strip("/").split("/")
            if len(parts) != 2 or parts[0] != "cameras":
                self._reply(404, {"detail": "Not found"})
                return
            try:
                self._reply(200, manager.status(parts[1]))
            except KeyError:
                self._reply(404, {"detail": "Camera not found"})

        def do_POST(self):
            if not self._authorized():
                self._reply(401, {"detail": "Stream control authentication required"})
                return
            parts = self.path.strip("/").split("/")
            if len(parts) != 3 or parts[0] != "cameras" or parts[2] not in {"start", "stop"}:
                self._reply(404, {"detail": "Not found"})
                return
            try:
                result = manager.start_camera(parts[1]) if parts[2] == "start" else manager.stop_camera(parts[1])
                self._reply(200, result)
            except KeyError:
                self._reply(404, {"detail": "Camera not found"})

        def log_message(self, _format, *_args):
            return

    return Handler


def wait_for_media(host, port):
    while running:
        try:
            with socket.create_connection((host, port), timeout=1):
                return
        except OSError:
            time.sleep(0.5)


def main():
    global running
    ffmpeg = os.getenv("FFMPEG_BIN", "ffmpeg")
    master = os.getenv("RTSP_CREDENTIAL_MASTER", "")
    host = os.getenv("RTSP_HOST", "mediamtx")
    port = int(os.getenv("RTSP_PORT", "8554"))
    control_port = int(os.getenv("STREAM_CONTROL_PORT", "8090"))
    if len(master) < 32:
        raise SystemExit("RTSP_CREDENTIAL_MASTER must contain at least 32 characters")

    cameras = load_cameras()
    if camera_id := os.getenv("RANGE_CAMERA_ID"):
        cameras = [c for c in cameras if c["device_id"] == camera_id]
        if len(cameras) != 1:
            raise SystemExit("Unknown namespace camera")
    manager = PublisherManager(cameras, ffmpeg, master, host, port, os.getenv("CAMERA_OFFLINE_IDS", ""))
    token = stream_control_password(master)
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    wait_for_media(host, port)

    server = ThreadingHTTPServer((os.getenv("STREAM_CONTROL_HOST", "0.0.0.0"), control_port), control_handler(manager, token))
    server.daemon_threads = True
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        while running:
            manager.supervise()
            time.sleep(0.1)
    finally:
        server.shutdown()
        server.server_close()
        manager.stop_all()
        server_thread.join(timeout=2)


if __name__ == "__main__":
    main()
