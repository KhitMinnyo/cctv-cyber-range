import os
import signal
import socket
import subprocess
import time
from urllib.parse import quote


CAMERAS = os.getenv("CAMERA_IDS", ",".join(f"CAM-{number:02d}" for number in range(1, 13))).split(",")
running = True


def stop(_signum, _frame):
    global running
    running = False


def ffmpeg_command(camera_id: str, ffmpeg: str, password: str, host: str, port: int):
    number = int(camera_id[-2:])
    path = camera_id.lower()
    publish_password = quote(password, safe="")
    url = f"rtsp://camera-publisher:{publish_password}@{host}:{port}/{path}/stream1"
    return [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel", "error",
        "-re",
        "-f", "lavfi",
        "-i", "testsrc2=size=640x360:rate=5",
        "-vf", f"hue=h={number * 23}",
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
    password = os.getenv("RTSP_PUBLISH_PASSWORD", "")
    host = os.getenv("RTSP_HOST", "mediamtx")
    port = int(os.getenv("RTSP_PORT", "8554"))
    if not password:
        raise SystemExit("RTSP_PUBLISH_PASSWORD must be configured")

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
        for camera_id in CAMERAS:
            process = processes.get(camera_id)
            if process is None or process.poll() is not None:
                processes[camera_id] = subprocess.Popen(ffmpeg_command(camera_id, ffmpeg, password, host, port))
        time.sleep(0.5)

    for process in processes.values():
        if process.poll() is None:
            process.terminate()
    for process in processes.values():
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    main()
