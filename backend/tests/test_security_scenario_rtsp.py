import base64
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import pytest
import yaml

from app.camera_config import camera_by_id, camera_password, camera_username, control_api_password, load_cameras, media_auth_callback_password
from app.device_store import DeviceBehaviorStore
from app.security_scenarios import SecurityScenarioEngine

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "streaming"))
from generate_config import build_config  # noqa: E402

MASTER = "security-scenario-rtsp-master-secret-0123456789"
MEDIAMTX_BIN = os.getenv("MEDIAMTX_BIN")
FFMPEG_BIN = os.getenv("FFMPEG_BIN")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def api_request(url, master):
    credentials = base64.b64encode(f"range-control:{control_api_password(master)}".encode()).decode()
    return urlopen(Request(url, headers={"Authorization": f"Basic {credentials}"}), timeout=1)


def read_frame(ffmpeg, url):
    return subprocess.run(
        [ffmpeg, "-nostdin", "-v", "error", "-rtsp_transport", "tcp", "-timeout", "5000000", "-i", url, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
        capture_output=True,
        timeout=12,
    )


@pytest.mark.skipif(not MEDIAMTX_BIN or not FFMPEG_BIN, reason="Set native MediaMTX and FFmpeg binaries for RTSP vulnerability verification")
def test_anonymous_rtsp_scenario_requires_activation_and_records_real_frame_evidence(tmp_path, monkeypatch):
    rtsp_port, api_port, device_port = free_port(), free_port(), free_port()
    database = tmp_path / "device-state.sqlite3"
    callback_token = media_auth_callback_password(MASTER)
    callback_url = f"http://127.0.0.1:{device_port}/internal/media-auth/{callback_token}"
    config = build_config(MASTER, auth_callback_url=callback_url)
    config["rtspAddress"] = f"127.0.0.1:{rtsp_port}"
    config["apiAddress"] = f"127.0.0.1:{api_port}"
    config_path = tmp_path / "mediamtx.yml"
    config_path.write_text(yaml.safe_dump(config, sort_keys=False))
    media_log = (tmp_path / "mediamtx.log").open("w+")
    publisher_log = (tmp_path / "publisher.log").open("w+")
    device_log = (tmp_path / "device.log").open("w+")
    env = os.environ.copy()
    env.update({"RTSP_CREDENTIAL_MASTER": MASTER, "DEVICE_STATE_PATH": str(database)})
    device_env = env.copy()
    device_env.update({
        "CAMERA_CONFIG_DIR": str(ROOT / "config"),
        "DEVICE_HTTP_PORT": str(device_port),
        "DEVICE_HTTPS_PORT": str(free_port()),
        "DEVICE_HTTP_PUBLIC_BASE_URL": f"http://127.0.0.1:{device_port}",
        "ENABLE_SECURITY_SCENARIOS": "true",
        "SCENARIO_LAB_ISOLATION_ACK": "ISOLATED_LOOPBACK_LAB",
        "SCENARIO_LAB_ID": "native-loopback-security-test",
    })
    media = subprocess.Popen([MEDIAMTX_BIN, str(config_path)], env=env, stdout=media_log, stderr=subprocess.STDOUT)
    device_service = None
    publisher = None
    try:
        device_service = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.device_service:app", "--host", "127.0.0.1", "--port", str(device_port)],
            cwd=ROOT / "backend", env=device_env, stdout=device_log, stderr=subprocess.STDOUT,
        )
        for _ in range(100):
            if device_service.poll() is not None:
                pytest.fail(f"Device service exited: {(tmp_path / 'device.log').read_text()}")
            try:
                with urlopen(f"http://127.0.0.1:{device_port}/health", timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("Device service did not become ready for MediaMTX auth callbacks")

        media_api_url = f"http://127.0.0.1:{api_port}/v3/paths/list"
        for _ in range(100):
            try:
                with api_request(media_api_url, MASTER) as response:
                    json.load(response)
                break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("MediaMTX external-auth API did not become ready")

        publisher_env = env.copy()
        publisher_env.update({"FFMPEG_BIN": FFMPEG_BIN, "RTSP_HOST": "127.0.0.1", "RTSP_PORT": str(rtsp_port), "STREAM_CONTROL_PORT": "0"})
        publisher = subprocess.Popen([sys.executable, str(ROOT / "streaming/publisher.py")], env=publisher_env, stdout=publisher_log, stderr=subprocess.STDOUT)
        expected = {camera["stream"]["path"] for camera in load_cameras()}
        for _ in range(160):
            if publisher.poll() is not None:
                pytest.fail(f"Publisher exited: {(tmp_path / 'publisher.log').read_text()}")
            with api_request(media_api_url, MASTER) as response:
                ready = {item["name"] for item in json.load(response).get("items", []) if item.get("ready")}
            if expected.issubset(ready):
                break
            time.sleep(0.25)
        else:
            pytest.fail("RTSP publisher paths were not ready through the external auth callback")

        monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
        monkeypatch.setenv("MEDIA_AUTH_CALLBACK_ENABLED", "true")
        monkeypatch.setenv("ENABLE_SECURITY_SCENARIOS", "true")
        monkeypatch.setenv("SCENARIO_LAB_ISOLATION_ACK", "ISOLATED_LOOPBACK_LAB")
        monkeypatch.setenv("SCENARIO_LAB_ID", "native-loopback-rtsp-test")
        monkeypatch.setenv("MEDIAMTX_API_URL", f"http://127.0.0.1:{api_port}")
        monkeypatch.setenv("RTSP_INTERNAL_BASE_URL", f"rtsp://127.0.0.1:{rtsp_port}")
        monkeypatch.setenv("DEVICE_EMULATOR_INTERNAL_URL", f"http://127.0.0.1:{device_port}")
        monkeypatch.setenv("DEVICE_HTTP_PUBLIC_BASE_URL", f"http://127.0.0.1:{device_port}")
        store = DeviceBehaviorStore(database, master=MASTER)
        engine = SecurityScenarioEngine(store)
        camera = camera_by_id("CAM-01")
        anonymous_url = f"rtsp://127.0.0.1:{rtsp_port}/{camera['stream']['path']}"
        rejected = read_frame(FFMPEG_BIN, anonymous_url)
        assert rejected.returncode != 0

        active = engine.activate("anonymous-rtsp", "CAM-01")
        assert active["enabled"] is True
        anonymous_frame = read_frame(FFMPEG_BIN, anonymous_url)
        assert anonymous_frame.returncode == 0 and anonymous_frame.stdout.startswith(b"\xff\xd8")

        peer = camera_by_id("CAM-02")
        peer_url = f"rtsp://127.0.0.1:{rtsp_port}/{peer['stream']['path']}"
        peer_anonymous = read_frame(FFMPEG_BIN, peer_url)
        assert peer_anonymous.returncode != 0
        viewer_url = f"rtsp://{camera_username(camera)}:{quote(camera_password(camera, master=MASTER), safe='')}@127.0.0.1:{rtsp_port}/{camera['stream']['path']}"
        authenticated = read_frame(FFMPEG_BIN, viewer_url)
        assert authenticated.returncode == 0 and authenticated.stdout.startswith(b"\xff\xd8")

        assert engine.runtime_enabled()
        assert store.active_scenario("CAM-01", "anonymous-rtsp")["enabled"] is True
        verification = engine.verify("anonymous-rtsp", "CAM-01")
        assert verification["verified"] is True, verification
        assert verification["evidence"]["frame_sha256"]
        findings = store.findings("CAM-01")
        assert len(findings) == 1 and findings[0]["status"] == "verified"

        engine.deactivate("anonymous-rtsp", "CAM-01")
        remediated = read_frame(FFMPEG_BIN, anonymous_url)
        assert remediated.returncode != 0
        post_reset = engine.verify("anonymous-rtsp", "CAM-01")
        assert post_reset["status"] == "remediated"
        assert store.findings("CAM-01")[0]["status"] == "resolved"
    finally:
        for process, log in ((publisher, publisher_log), (device_service, device_log), (media, media_log)):
            if process is not None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            log.close()
