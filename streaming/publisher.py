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

CONFIG_DIR = Path(os.getenv("CAMERA_CONFIG_DIR", Path(__file__).resolve().parents[1] / "config"))
sys.path.insert(0, str(CONFIG_DIR))
from camera_manifest import camera_password, camera_username, load_cameras, stream_control_password  # noqa: E402
from scenes import scene_for_camera  # noqa: E402

running = True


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


def ffmpeg_command(camera: dict, ffmpeg: str, master: str, host: str, port: int):
    stream = camera["stream"]
    font_file = ffmpeg_font_file()
    if not font_file:
        raise RuntimeError("No camera overlay font found; set CAMERA_FONT_FILE")
    username = camera_username(camera, "publisher")
    password = camera_password(camera, "publisher", master)
    url = f"rtsp://{username}:{password}@{host}:{port}/{stream['path']}"
    number = int(camera["device_id"][-2:])
    door_x = (18 + (number * 13) % 60) / 100
    scene = scene_for_camera(camera)
    phase = number * 1.37
    subject_x = f"(iw-iw*0.07)*mod(t*0.075+{phase:.2f},1)"
    filters = ",".join((
        f"drawbox=x=0:y=0:w=iw:h=ih*0.69:color={scene['wall']}:t=fill",
        f"drawbox=x=0:y=ih*0.69:w=iw:h=ih*0.31:color={scene['floor']}:t=fill",
        "drawbox=x=0:y=ih*0.675:w=iw:h=ih*0.012:color=0xd0ccc0@0.55:t=fill",
        f"drawbox=x=iw*{door_x}:y=ih*0.14:w=iw*0.14:h=ih*0.535:color=0x333934:t=fill",
        f"drawbox=x=iw*{door_x+0.018:.2f}:y=ih*0.17:w=iw*0.105:h=ih*0.48:color={scene['accent']}@0.45:t=fill",
        "drawbox=x=iw*0.06:y=ih*0.20:w=iw*0.19:h=ih*0.24:color=0xb8c0b4@0.75:t=fill",
        "drawbox=x=iw*0.06:y=ih*0.185:w=iw*0.19:h=ih*0.018:color=0x363b38:t=fill",
        "drawbox=x=iw*0.055:y=ih*0.44:w=iw*0.20:h=ih*0.015:color=0x373a36:t=fill",
        "drawbox=x=iw*0.38:y=ih*0.12:w=iw*0.22:h=ih*0.025:color=0xe1ddc8@0.85:t=fill",
        "drawbox=x=iw*0.43:y=ih*0.72:w=iw*0.012:h=ih*0.25:color=0xb7ad8d@0.5:t=fill",
        f"drawbox=x='{subject_x}':y=ih*0.49:w=iw*0.055:h=ih*0.20:color=0x202729:t=fill",
        f"drawbox=x='({subject_x})+iw*0.008':y=ih*0.435:w=iw*0.039:h=ih*0.065:color=0xb5a38d:t=fill",
        f"drawbox=x='iw-iw*0.09-iw*0.08*mod(t*0.035+{phase/2:.2f},1)':y=ih*0.60:w=iw*0.075:h=ih*0.075:color={scene['accent']}:t=fill:enable='lt(mod(t+{phase:.2f},24),8)'",
        f"drawtext=fontfile='{font_file}':text='MOTION | {scene['label']} | CH{number:02d}':fontcolor=0xffffc8:fontsize=15:box=1:boxcolor=0x181c1c@0.8:x=w-tw-12:y=12",
        f"drawtext=fontfile='{font_file}':text='{camera['device_id']} | {camera['location']}':fontcolor=white:fontsize=20:box=1:boxcolor=black@0.65:x=12:y=12",
        f"drawtext=fontfile='{font_file}':text='%{{localtime}}':fontcolor=white:fontsize=16:box=1:boxcolor=black@0.65:x=12:y=40",
        f"hue=h={stream['hue']},noise=alls=3:allf=t+u,eq=brightness=-0.03:contrast=1.08,vignette=PI/5",
    ))
    return [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel", "error",
        "-re",
        "-f", "lavfi",
        "-i", f"color=c=0x26332c:s={stream['width']}x{stream['height']}:r={stream['fps']}",
        "-vf", filters,
        "-an",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-tune", "zerolatency",
        "-threads", "1",
        "-g", str(stream["fps"] * 2),
        "-pix_fmt", "yuv420p",
        "-f", "rtsp",
        "-rtsp_transport", "tcp",
        url,
    ]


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

    manager = PublisherManager(load_cameras(), ffmpeg, master, host, port, os.getenv("CAMERA_OFFLINE_IDS", ""))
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
