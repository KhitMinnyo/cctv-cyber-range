import json
import base64
import os
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
from urllib.request import HTTPError, Request, urlopen

import pytest
import yaml
from PIL import Image
from io import BytesIO
from fastapi.testclient import TestClient

from app.camera_config import camera_by_id, camera_password, camera_username, control_api_password, load_cameras
from app.main import app as api_app
from app.streaming import aggregate_rtsp_status, rtsp_statuses

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "streaming"))
from generate_config import build_config  # noqa: E402
from publisher import ffmpeg_command  # noqa: E402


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


def media_api_request(url: str, master: str):
    token = base64.b64encode(f"range-control:{control_api_password(master)}".encode()).decode()
    return urlopen(Request(url, headers={"Authorization": f"Basic {token}"}), timeout=1)


@pytest.mark.skipif(not MEDIAMTX_BIN or not FFMPEG_BIN, reason="Set MEDIAMTX_BIN and FFMPEG_BIN to run the RTSP interoperability test")
def test_twelve_rtsp_paths_publish_and_enforce_secure_profile_auth(tmp_path, monkeypatch):
    rtsp_port = available_port()
    api_port = available_port()
    hls_port = available_port()
    control_port = available_port()
    master = "phase2a-integration-master-secret-0123456789"
    config = build_config(master)
    config["rtspAddress"] = f"127.0.0.1:{rtsp_port}"
    config["apiAddress"] = f"127.0.0.1:{api_port}"
    config["hlsAddress"] = f"127.0.0.1:{hls_port}"
    config_path = tmp_path / "mediamtx.yml"
    config_path.write_text(yaml.safe_dump(config, sort_keys=False))

    env = os.environ.copy()
    env["RTSP_CREDENTIAL_MASTER"] = master
    env["ENABLE_VULNERABLE_RTSP"] = "false"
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
                with media_api_request(api_url, master) as response:
                    json.load(response)
                break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("MediaMTX API did not become ready")
        with pytest.raises(HTTPError) as unauthorized:
            urlopen(api_url, timeout=1)
        assert unauthorized.value.code == 401

        publisher_env = env.copy()
        publisher_env.update({"FFMPEG_BIN": FFMPEG_BIN, "RTSP_HOST": "127.0.0.1", "RTSP_PORT": str(rtsp_port), "STREAM_CONTROL_HOST": "127.0.0.1", "STREAM_CONTROL_PORT": str(control_port)})
        publisher = subprocess.Popen([sys.executable, str(ROOT / "streaming/publisher.py")], env=publisher_env, stdout=publisher_log, stderr=subprocess.STDOUT)

        for _ in range(100):
            try:
                with urlopen(f"http://127.0.0.1:{control_port}/health", timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("Per-camera stream control did not become ready")
        with pytest.raises(HTTPError) as unauthenticated_control:
            urlopen(Request(f"http://127.0.0.1:{control_port}/cameras/CAM-12/stop", data=b"", method="POST"), timeout=1)
        assert unauthenticated_control.value.code == 401

        ready_paths = set()
        cameras = load_cameras()
        expected_paths = {camera["stream"]["path"] for camera in cameras}
        alias_paths = {camera["stream"]["compat_path"] for camera in cameras}
        configured_paths = set()
        for _ in range(120):
            if publisher.poll() is not None:
                pytest.fail("FFmpeg publisher exited unexpectedly")
            with media_api_request(api_url, master) as response:
                paths = json.load(response).get("items", [])
            ready_paths = {path["name"] for path in paths if path.get("ready")}
            configured_paths = {path["name"] for path in paths}
            if expected_paths.issubset(ready_paths) and alias_paths.issubset(configured_paths):
                break
            time.sleep(0.25)
        assert expected_paths.issubset(ready_paths), f"ready={ready_paths}\nMediaMTX:\n{(tmp_path / 'mediamtx.log').read_text()}\nPublisher/FFmpeg:\n{(tmp_path / 'publisher.log').read_text()}"
        assert alias_paths.issubset(configured_paths)
        monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", master)
        monkeypatch.setenv("MEDIAMTX_API_URL", f"http://127.0.0.1:{api_port}")
        statuses = rtsp_statuses([f"CAM-{number:02d}" for number in range(1, 13)])
        assert set(statuses.values()) == {"online"}

        decoded_frames = {}
        def read_camera(camera):
            username = camera_username(camera)
            password = quote(camera_password(camera, "viewer", master), safe="")
            url = f"rtsp://{username}:{password}@127.0.0.1:{rtsp_port}/{camera['stream']['path']}"
            return grab_frame(FFMPEG_BIN, url)

        with ThreadPoolExecutor(max_workers=6) as pool:
            frames = list(pool.map(read_camera, cameras))
        for camera, frame in zip(cameras, frames):
            device_id = camera["device_id"]
            assert frame.returncode == 0, frame.stderr.decode(errors="replace")
            assert frame.stdout.startswith(b"\xff\xd8")
            dimensions = Image.open(BytesIO(frame.stdout)).size
            expected = (camera["stream"]["width"], camera["stream"]["height"])
            assert dimensions == expected
            if device_id in ("CAM-01", "CAM-03"):
                decoded_frames[device_id] = frame.stdout
                failed_url = f"rtsp://{camera_username(camera)}:wrong-viewer-password@127.0.0.1:{rtsp_port}/{camera['stream']['path']}"
                assert grab_frame(FFMPEG_BIN, failed_url).returncode != 0

        camera01 = camera_by_id("CAM-01")
        camera03 = camera_by_id("CAM-03")
        cross_camera_url = f"rtsp://{camera_username(camera03)}:{quote(camera_password(camera03, 'viewer', master), safe='')}@127.0.0.1:{rtsp_port}/{camera01['stream']['path']}"
        assert grab_frame(FFMPEG_BIN, cross_camera_url).returncode != 0
        wrong_publish = ffmpeg_command(camera01, FFMPEG_BIN, "wrong-publisher-master-secret-000000", "127.0.0.1", rtsp_port)
        assert subprocess.run(wrong_publish, capture_output=True, timeout=10).returncode != 0

        alias_url = f"rtsp://{camera_username(camera01)}:{quote(camera_password(camera01, 'viewer', master), safe='')}@127.0.0.1:{rtsp_port}/{camera01['stream']['compat_path']}"
        alias_frame = grab_frame(FFMPEG_BIN, alias_url)
        assert alias_frame.returncode == 0
        assert alias_frame.stdout.startswith(b"\xff\xd8")
        anonymous_alias_url = f"rtsp://127.0.0.1:{rtsp_port}/{camera01['stream']['compat_path']}"
        assert grab_frame(FFMPEG_BIN, anonymous_alias_url).returncode != 0

        assert decoded_frames["CAM-01"] != decoded_frames["CAM-03"]
        time.sleep(1.1)
        moving_frame = grab_frame(FFMPEG_BIN, f"rtsp://viewer-cam-01:{quote(camera_password(camera_by_id('CAM-01'), 'viewer', master), safe='')}@127.0.0.1:{rtsp_port}/cam-01/stream1")
        assert moving_frame.returncode == 0
        assert decoded_frames["CAM-01"] != moving_frame.stdout

        camera = camera_by_id("CAM-03")
        token = base64.b64encode(f"{camera_username(camera)}:{camera_password(camera, 'viewer', master)}".encode()).decode()
        hls_request = Request(f"http://127.0.0.1:{hls_port}/{camera['stream']['path']}/index.m3u8", headers={"Authorization": f"Basic {token}"})
        for _ in range(30):
            try:
                with urlopen(hls_request, timeout=2) as response:
                    playlist = response.read().decode()
                break
            except OSError:
                time.sleep(0.25)
        else:
            pytest.fail("Authenticated HLS playlist was not available")
        assert "#EXTM3U" in playlist

        monkeypatch.setenv("MEDIAMTX_HLS_URL", f"http://127.0.0.1:{hls_port}")
        monkeypatch.setenv("MEDIAMTX_API_URL", api_url.rsplit("/v3/paths/list", 1)[0])
        monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", master)
        monkeypatch.setenv("STREAM_CONTROL_URL", f"http://127.0.0.1:{control_port}")
        with TestClient(api_app) as api_client:
            camera_response = api_client.get("/api/cameras/CAM-03")
            assert camera_response.json()["hls_url"] == "/api/cameras/CAM-03/hls/index.m3u8"
            proxy_playlist = api_client.get(camera_response.json()["hls_url"])
            assert proxy_playlist.status_code == 200
            assert "#EXTM3U" in proxy_playlist.text
            segment_paths = [line for line in proxy_playlist.text.splitlines() if line and not line.startswith("#")]
            assert segment_paths and segment_paths[0].startswith("/api/cameras/CAM-03/hls/")
            segment = api_client.get(segment_paths[0])
            assert segment.status_code == 200, f"URI {segment_paths[0]} failed: {segment.status_code} {segment.text[:200]}\nPlaylist:\n{proxy_playlist.text}"
            assert len(segment.content) > 0

            stopped = api_client.post("/api/cameras/CAM-12/stream/stop", headers={"Origin": "http://localhost:8080"})
            assert stopped.status_code == 200 and stopped.json()["state"] == "stopped"
            for _ in range(80):
                statuses = rtsp_statuses([f"CAM-{number:02d}" for number in range(1, 13)])
                if statuses.get("CAM-12") == "offline" and sum(value == "online" for value in statuses.values()) == 11:
                    break
                time.sleep(0.25)
            assert statuses["CAM-12"] == "offline"
            assert aggregate_rtsp_status(statuses) == "degraded"

            started = api_client.post("/api/cameras/CAM-12/stream/start", headers={"Origin": "http://localhost:8080"})
            assert started.status_code == 200
            for _ in range(120):
                if publisher.poll() is not None:
                    pytest.fail("FFmpeg publisher exited during camera reconnection")
                statuses = rtsp_statuses([f"CAM-{number:02d}" for number in range(1, 13)])
                if all(value == "online" for value in statuses.values()):
                    break
                time.sleep(0.25)
            assert statuses["CAM-12"] == "online"
            assert aggregate_rtsp_status(statuses) == "online"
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
