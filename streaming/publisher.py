import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

CONFIG_DIR = Path(os.getenv("CAMERA_CONFIG_DIR", Path(__file__).resolve().parents[1] / "config"))
sys.path.insert(0, str(CONFIG_DIR))
from camera_manifest import camera_password, camera_username, load_cameras  # noqa: E402
running = True


def stop(_signum, _frame):
    global running
    running = False


def configured_cameras(cameras, offline_ids):
    offline = {camera_id.strip().upper() for camera_id in offline_ids.split(",") if camera_id.strip()}
    return [camera for camera in cameras if camera["device_id"] not in offline]


def ffmpeg_command(camera: dict, ffmpeg: str, master: str, host: str, port: int):
    stream = camera["stream"]
    username = camera_username(camera, "publisher")
    password = camera_password(camera, "publisher", master)
    url = f"rtsp://{username}:{password}@{host}:{port}/{stream['path']}"
    return [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel", "error",
        "-re",
        "-f", "lavfi",
        "-i", f"{stream['pattern']}=size={stream['width']}x{stream['height']}:rate={stream['fps']}",
        "-vf", f"hue=h={stream['hue']}",
        "-an",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-tune", "zerolatency",
        "-threads", "1",
        "-g", "10",
        "-pix_fmt", "yuv420p",
        "-f", "rtsp",
        "-rtsp_transport", "tcp",
        url,
    ]


def main():
    ffmpeg = os.getenv("FFMPEG_BIN", "ffmpeg")
    master = os.getenv("RTSP_CREDENTIAL_MASTER", "")
    host = os.getenv("RTSP_HOST", "mediamtx")
    port = int(os.getenv("RTSP_PORT", "8554"))
    if len(master) < 32:
        raise SystemExit("RTSP_CREDENTIAL_MASTER must contain at least 32 characters")

    cameras = load_cameras()
    cameras = configured_cameras(cameras, os.getenv("CAMERA_OFFLINE_IDS", ""))

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while running:
        try:
            with socket.create_connection((host, port), timeout=1):
                break
        except OSError:
            time.sleep(0.5)
    processes = {}
    while running:
        for camera in cameras:
            camera_id = camera["device_id"]
            process = processes.get(camera_id)
            if process is None or process.poll() is not None:
                processes[camera_id] = subprocess.Popen(ffmpeg_command(camera, ffmpeg, master, host, port))
        time.sleep(0.5)

    active = [process for process in processes.values() if process.poll() is None]
    for process in active:
        process.send_signal(signal.SIGINT)
    deadline = time.monotonic() + 4
    while active and time.monotonic() < deadline:
        active = [process for process in active if process.poll() is None]
        time.sleep(0.05)
    for process in active:
        process.kill()
    for process in processes.values():
        process.wait()


if __name__ == "__main__":
    main()
