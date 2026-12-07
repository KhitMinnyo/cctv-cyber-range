import base64
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
from urllib.request import Request, urlopen

import pytest
import yaml
from fastapi.testclient import TestClient

from app.camera_config import control_api_password, load_cameras, nvr_control_password
from app.main import app as api_app
from app.nvr_models import RecordingPolicyInput
from app.nvr_service import app as nvr_app
from app.nvr_store import NvrStore

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "streaming"))
from generate_config import build_config  # noqa: E402

MEDIAMTX_BIN = os.getenv("MEDIAMTX_BIN")
FFMPEG_BIN = os.getenv("FFMPEG_BIN")
MASTER = "nvr-integration-master-secret-0123456789"


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def media_api(url: str):
    credential = base64.b64encode(f"range-control:{control_api_password(MASTER)}".encode()).decode()
    return urlopen(Request(url, headers={"Authorization": f"Basic {credential}"}), timeout=0.3)


def policy(mode: str, **overrides):
    return RecordingPolicyInput(mode=mode, **overrides).model_dump()


def wait_for_completed(client, token, camera_ids, timeout=35, source=None):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get("/recordings?limit=1000", headers={"X-NVR-Token": token})
        assert response.status_code == 200
        records = response.json()
        found = {
            camera_id: next((record for record in records if record["camera_id"] == camera_id and record["status"] == "completed" and (source is None or record["source"] == source)), None)
            for camera_id in camera_ids
        }
        if all(found.values()):
            return found
        time.sleep(0.3)
    service_status = client.get("/status", headers={"X-NVR-Token": token}).json()
    pytest.fail(f"Timed out waiting for completed recordings: {camera_ids}; latest={records[:4]}; channels={service_status['cameras'][:3]}")


@pytest.mark.skipif(not MEDIAMTX_BIN or not FFMPEG_BIN, reason="Set MEDIAMTX_BIN and FFMPEG_BIN to run real NVR recording integration")
def test_nvr_records_two_streams_scales_to_twelve_and_recovers(tmp_path, monkeypatch):
    rtsp_port, api_port = available_port(), available_port()
    media_config = build_config(MASTER)
    media_config["rtspAddress"] = f"127.0.0.1:{rtsp_port}"
    media_config["apiAddress"] = f"127.0.0.1:{api_port}"
    config_path = tmp_path / "mediamtx.yml"
    config_path.write_text(yaml.safe_dump(media_config, sort_keys=False))
    media_log = (tmp_path / "mediamtx.log").open("w+")
    publisher_log = (tmp_path / "publisher.log").open("w+")
    nvr_log = (tmp_path / "nvr.log").open("w+")
    env = os.environ.copy()
    env.update({"RTSP_CREDENTIAL_MASTER": MASTER, "ENABLE_VULNERABLE_RTSP": "false"})
    media = subprocess.Popen([MEDIAMTX_BIN, str(config_path)], env=env, stdout=media_log, stderr=subprocess.STDOUT)
    publisher = None
    nvr_process = None
    try:
        api_url = f"http://127.0.0.1:{api_port}/v3/paths/list"
        for _ in range(120):
            if media.poll() is not None:
                pytest.fail(f"MediaMTX exited: {(tmp_path / 'mediamtx.log').read_text()}")
            try:
                with media_api(api_url) as response:
                    json.load(response)
                break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("MediaMTX API did not become ready")

        publisher_env = env.copy()
        publisher_env.update({"FFMPEG_BIN": FFMPEG_BIN, "RTSP_HOST": "127.0.0.1", "RTSP_PORT": str(rtsp_port), "STREAM_CONTROL_PORT": "0"})
        publisher = subprocess.Popen([sys.executable, str(ROOT / "streaming/publisher.py")], env=publisher_env, stdout=publisher_log, stderr=subprocess.STDOUT)
        expected_paths = {camera["stream"]["path"] for camera in load_cameras()}
        for _ in range(160):
            if publisher.poll() is not None:
                pytest.fail(f"Publisher exited: {(tmp_path / 'publisher.log').read_text()}")
            with media_api(api_url) as response:
                paths = json.load(response).get("items", [])
            if expected_paths.issubset({path["name"] for path in paths if path.get("ready")}):
                break
            time.sleep(0.25)
        else:
            pytest.fail("All synthetic RTSP sources did not become ready")

        storage = tmp_path / "nvr-data"
        monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
        monkeypatch.setenv("RTSP_RECORD_BASE_URL", f"rtsp://127.0.0.1:{rtsp_port}")
        monkeypatch.setenv("NVR_STORAGE_PATH", str(storage))
        monkeypatch.delenv("NVR_DATABASE_PATH", raising=False)
        monkeypatch.setenv("NVR_MAX_STORAGE_BYTES", str(10 * 1024**3))
        monkeypatch.setenv("NVR_SEGMENT_SECONDS", "3")
        monkeypatch.setenv("NVR_TICK_SECONDS", "0.2")
        monkeypatch.setenv("FFMPEG_BIN", FFMPEG_BIN)
        store = NvrStore()
        store.initialize_policies(load_cameras())
        for camera in load_cameras():
            store.save_policy(camera["device_id"], policy("off"))

        token = nvr_control_password(MASTER)
        completed = {}
        with TestClient(nvr_app) as client:
            assert client.get("/health").json()["service"] == "nvr"
            assert client.get("/status").status_code == 401

            for camera_id in ("CAM-01", "CAM-02"):
                assert client.put(f"/cameras/{camera_id}/policy", json=policy("continuous"), headers={"X-NVR-Token": token}).status_code == 200
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                status = client.get("/status", headers={"X-NVR-Token": token}).json()
                if status["recording_cameras"] >= 2:
                    break
                time.sleep(0.1)
            assert status["recording_cameras"] >= 2

            first_two = wait_for_completed(client, token, ["CAM-01", "CAM-02"])
            completed.update(first_two)
            selected = first_two["CAM-01"]
            assert selected["file_size_bytes"] > 1000
            duration = datetime.fromisoformat(selected["ended_at"]) - datetime.fromisoformat(selected["started_at"])
            assert 0 < duration.total_seconds() < 8
            media_response = client.get(f"/recordings/{selected['id']}/media", headers={"X-NVR-Token": token, "Range": "bytes=0-1023"})
            assert media_response.status_code == 206
            assert media_response.headers["content-range"].startswith("bytes 0-1023/")
            assert len(media_response.content) == 1024
            capture_path = tmp_path / "camera01-recording.mp4"
            capture_path.write_bytes(client.get(f"/recordings/{selected['id']}/media", headers={"X-NVR-Token": token}).content)
            decoded = subprocess.run([FFMPEG_BIN, "-v", "error", "-i", str(capture_path), "-frames:v", "1", "-f", "null", "-"], capture_output=True, timeout=15)
            assert decoded.returncode == 0, decoded.stderr.decode(errors="replace")
            snapshot = client.get("/cameras/CAM-01/snapshot", headers={"X-NVR-Token": token})
            assert snapshot.status_code == 200 and snapshot.headers["content-type"] == "image/jpeg"
            assert snapshot.content.startswith(b"\xff\xd8")

            for number in range(3, 13):
                camera_id = f"CAM-{number:02d}"
                assert client.put(f"/cameras/{camera_id}/policy", json=policy("continuous"), headers={"X-NVR-Token": token}).status_code == 200
            scale_up = wait_for_completed(client, token, [f"CAM-{number:02d}" for number in range(1, 13)], timeout=45)
            completed.update(scale_up)
            assert len(completed) == 12

            def decode_recording(record):
                path = storage / record["file_location"]
                result = subprocess.run([FFMPEG_BIN, "-v", "error", "-i", str(path), "-frames:v", "1", "-f", "null", "-"], capture_output=True, timeout=15)
                return record["camera_id"], result.returncode, result.stderr.decode(errors="replace")

            with ThreadPoolExecutor(max_workers=4) as pool:
                decoded_all = list(pool.map(decode_recording, completed.values()))
            assert all(code == 0 for _, code, _ in decoded_all), decoded_all

            for camera in load_cameras():
                client.put(f"/cameras/{camera['device_id']}/policy", json=policy("off"), headers={"X-NVR-Token": token})
            now = datetime.now(timezone.utc)
            schedule_days = sorted({now.weekday(), (now.weekday() - 1) % 7})
            scheduled = policy(
                "scheduled",
                schedule_start=(now - timedelta(minutes=1)).strftime("%H:%M"),
                schedule_end=(now + timedelta(minutes=2)).strftime("%H:%M"),
                schedule_days=schedule_days,
            )
            client.put("/cameras/CAM-01/policy", json=scheduled, headers={"X-NVR-Token": token})
            scheduled_record = wait_for_completed(client, token, ["CAM-01"], source="scheduled", timeout=25)["CAM-01"]
            assert scheduled_record["source"] == "scheduled"

            client.put("/cameras/CAM-01/policy", json=policy("off"), headers={"X-NVR-Token": token})
            motion = policy("motion", motion_threshold=1, motion_clip_seconds=2)
            client.put("/cameras/CAM-01/policy", json=motion, headers={"X-NVR-Token": token})
            motion_record = wait_for_completed(client, token, ["CAM-01"], source="motion", timeout=45)["CAM-01"]
            assert motion_record["source"] == "motion"

            all_records = client.get("/recordings?camera_id=CAM-01&limit=100", headers={"X-NVR-Token": token}).json()
            assert any(item["source"] == "scheduled" for item in all_records)
            assert any(item["source"] == "motion" for item in all_records)

            for camera in load_cameras():
                client.put(f"/cameras/{camera['device_id']}/policy", json=policy("off"), headers={"X-NVR-Token": token})
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                states = client.get("/status", headers={"X-NVR-Token": token}).json()["cameras"]
                if all(item["state"] == "off" for item in states):
                    break
                time.sleep(0.2)
            assert all(item["state"] == "off" for item in states)
            client.app.state.engine.max_storage_bytes = store.used_bytes() + 1
            before_quota = store.recording_counts()["total"]
            client.put("/cameras/CAM-01/policy", json=policy("continuous"), headers={"X-NVR-Token": token})
            deadline = time.monotonic() + 5
            quota_state = ""
            while time.monotonic() < deadline:
                channel = next(item for item in client.get("/status", headers={"X-NVR-Token": token}).json()["cameras"] if item["camera_id"] == "CAM-01")
                quota_state = channel["state"]
                if quota_state == "quota_exceeded":
                    break
                time.sleep(0.1)
            assert quota_state == "quota_exceeded"
            assert store.recording_counts()["total"] == before_quota
            assert client.get("/storage", headers={"X-NVR-Token": token}).json()["health"] == "quota_reached"
            assert client.get("/cameras/CAM-01/snapshot", headers={"X-NVR-Token": token}).status_code == 503

            client.app.state.engine.max_storage_bytes = store.used_bytes() + 600 * 1024
            client.put("/cameras/CAM-01/policy", json=policy("continuous"), headers={"X-NVR-Token": token})
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                channel = next(item for item in client.get("/status", headers={"X-NVR-Token": token}).json()["cameras"] if item["camera_id"] == "CAM-01")
                if channel["state"] == "recording":
                    break
                time.sleep(0.1)
            assert channel["state"] == "recording"
            before_live_quota = store.recording_counts()["total"]
            client.app.state.engine.max_storage_bytes = max(1, store.used_bytes() - 1)
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                status = client.get("/status", headers={"X-NVR-Token": token}).json()
                channel = next(item for item in status["cameras"] if item["camera_id"] == "CAM-01")
                if channel["state"] == "quota_exceeded" and status["sessions_active"] == 0:
                    break
                time.sleep(0.2)
            assert channel["state"] == "quota_exceeded"
            assert status["sessions_active"] == 0
            assert store.recording_counts()["total"] <= before_live_quota + 1

            client.put("/cameras/CAM-01/policy", json=policy("off"), headers={"X-NVR-Token": token})

        partial = store.create_recording("CAM-01", "CAM-01/restart-check.mp4", "continuous", 14)
        partial_path = storage / "CAM-01" / "restart-check.mp4.part"
        partial_path.parent.mkdir(parents=True, exist_ok=True)
        partial_path.write_bytes(b"unfinished segment")
        with TestClient(nvr_app) as restarted:
            assert restarted.get("/status", headers={"X-NVR-Token": token}).status_code == 200
            assert store.get_recording(partial["id"])["status"] == "interrupted"
            assert not partial_path.exists()
            assert store.get_recording(next(iter(completed.values()))["id"])["status"] == "completed"

        nvr_port = available_port()
        nvr_env = os.environ.copy()
        nvr_env["PYTHONPATH"] = str(ROOT / "backend") + os.pathsep + nvr_env.get("PYTHONPATH", "")
        nvr_process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.nvr_service:app", "--host", "127.0.0.1", "--port", str(nvr_port)],
            cwd=ROOT / "backend",
            env=nvr_env,
            stdout=nvr_log,
            stderr=subprocess.STDOUT,
        )
        monkeypatch.setenv("NVR_SERVICE_URL", f"http://127.0.0.1:{nvr_port}")
        for _ in range(100):
            if nvr_process.poll() is not None:
                pytest.fail(f"NVR service exited: {(tmp_path / 'nvr.log').read_text()}")
            try:
                with urlopen(f"http://127.0.0.1:{nvr_port}/health", timeout=0.2) as response:
                    if json.load(response).get("service") == "nvr":
                        break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("NVR service did not become ready")

        with TestClient(api_app) as api_client:
            api_status = api_client.get("/api/nvr/status")
            assert api_status.status_code == 200 and api_status.json()["camera_count"] == 12
            for _ in range(30):
                api_camera = api_client.get("/api/cameras/CAM-01")
                if api_camera.json()["recording_state"] == "off":
                    break
                time.sleep(0.1)
            assert api_camera.status_code == 200 and api_camera.json()["recording_state"] == "off"
            api_media = api_client.get(
                f"/api/nvr/recordings/{completed['CAM-01']['id']}/media",
                headers={"Range": "bytes=0-31"},
            )
            assert api_media.status_code == 206 and len(api_media.content) == 32
            api_snapshot = api_client.get("/api/nvr/cameras/CAM-01/snapshot")
            assert api_snapshot.status_code == 200 and api_snapshot.content.startswith(b"\xff\xd8")
            updated = api_client.put(
                "/api/nvr/cameras/CAM-01/policy",
                headers={"Origin": "http://localhost:8080"},
                json=policy("off"),
            )
            assert updated.status_code == 200 and updated.json()["mode"] == "off"
    finally:
        if nvr_process is not None:
            nvr_process.terminate()
            try:
                nvr_process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                nvr_process.kill()
                nvr_process.wait()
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
        nvr_log.close()
