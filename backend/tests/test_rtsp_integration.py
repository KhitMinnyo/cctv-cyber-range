import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

import pytest

from app.streaming import rtsp_statuses


ROOT = Path(__file__).resolve().parents[2]
MEDIAMTX_BIN = os.getenv("MEDIAMTX_BIN")
FFMPEG_BIN = os.getenv("FFMPEG_BIN")


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def grab_frame(ffmpeg: str, url: str):
    return subprocess.run(
        [ffmpeg, "-nostdin", "-v", "error", "-rtsp_transport", "tcp", "-i", url, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
        capture_output=True,
        timeout=12,
    )


@pytest.mark.skipif(not MEDIAMTX_BIN or not FFMPEG_BIN, reason="Set MEDIAMTX_BIN and FFMPEG_BIN to run the RTSP interoperability test")
def test_twelve_rtsp_paths_publish_and_enforce_secure_profile_auth(tmp_path, monkeypatch):
    rtsp_port = available_port()
    api_port = available_port()
    config_source = (ROOT / "streaming/mediamtx.yml").read_text()
    config_source = config_source.replace("rtspAddress: :8554", f"rtspAddress: 127.0.0.1:{rtsp_port}")
    config_source = config_source.replace("apiAddress: :9997", f"apiAddress: 127.0.0.1:{api_port}")
    config_path = tmp_path / "mediamtx.yml"
    config_path.write_text(config_source)

    env = os.environ.copy()
    env.update({"RTSP_PUBLISH_PASSWORD": "range-publish-lab", "MTX_AUTHINTERNALUSERS_0_PASS": "range-publish-lab", "MTX_AUTHINTERNALUSERS_2_PASS": "range-secure-lab"})
    media_log = (tmp_path / "mediamtx.log").open("w+")
    publisher_log = (tmp_path / "publisher.log").open("w+")
    media = subprocess.Popen([MEDIAMTX_BIN, str(config_path)], env=env, stdout=media_log, stderr=subprocess.STDOUT)
    publisher = None
    try:
        api_url = f"http://127.0.0.1:{api_port}/v3/paths/list"
        for _ in range(100):
            if media.poll() is not None:
                pytest.fail("MediaMTX exited before the API became available")
            try:
                with urlopen(api_url, timeout=0.2) as response:
                    json.load(response)
                break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("MediaMTX API did not become ready")

        publisher_env = env.copy()
        publisher_env.update({"FFMPEG_BIN": FFMPEG_BIN, "RTSP_HOST": "127.0.0.1", "RTSP_PORT": str(rtsp_port)})
        publisher = subprocess.Popen([sys.executable, str(ROOT / "streaming/publisher.py")], env=publisher_env, stdout=publisher_log, stderr=subprocess.STDOUT)

        ready_paths = set()
        for _ in range(120):
            if publisher.poll() is not None:
                pytest.fail("FFmpeg publisher exited unexpectedly")
            with urlopen(api_url, timeout=1) as response:
                paths = json.load(response).get("items", [])
            ready_paths = {path["name"] for path in paths if path.get("ready")}
            if len(ready_paths) == 12:
                break
            time.sleep(0.25)
        assert len(ready_paths) == 12, f"ready={ready_paths}\nMediaMTX:\n{(tmp_path / 'mediamtx.log').read_text()}\nPublisher/FFmpeg:\n{(tmp_path / 'publisher.log').read_text()}"
        monkeypatch.setenv("MEDIAMTX_API_URL", f"http://127.0.0.1:{api_port}")
        statuses = rtsp_statuses([f"CAM-{number:02d}" for number in range(1, 13)])
        assert set(statuses.values()) == {"online"}

        vulnerable_url = f"rtsp://127.0.0.1:{rtsp_port}/cam-01/stream1"
        vulnerable_frame = grab_frame(FFMPEG_BIN, vulnerable_url)
        assert vulnerable_frame.returncode == 0, vulnerable_frame.stderr.decode(errors="replace")
        assert vulnerable_frame.stdout.startswith(b"\xff\xd8")

        secure_url = f"rtsp://127.0.0.1:{rtsp_port}/cam-03/stream1"
        assert grab_frame(FFMPEG_BIN, secure_url).returncode != 0
        authenticated_url = f"rtsp://secure-viewer:{quote('range-secure-lab', safe='')}@127.0.0.1:{rtsp_port}/cam-03/stream1"
        secure_frame = grab_frame(FFMPEG_BIN, authenticated_url)
        assert secure_frame.returncode == 0, secure_frame.stderr.decode(errors="replace")
        assert secure_frame.stdout.startswith(b"\xff\xd8")
    finally:
        if publisher is not None:
            publisher.terminate()
            try:
                publisher.wait(timeout=8)
            except subprocess.TimeoutExpired:
                publisher.kill()
                publisher.wait()
        media.terminate()
        try:
            media.wait(timeout=8)
        except subprocess.TimeoutExpired:
            media.kill()
            media.wait()
        media_log.close()
        publisher_log.close()
