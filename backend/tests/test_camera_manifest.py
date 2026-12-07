import sys
from pathlib import Path

from app.camera_config import camera_password, camera_username, control_api_password, load_cameras

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "streaming"))
from generate_config import build_config  # noqa: E402
from publisher import configured_cameras, ffmpeg_command  # noqa: E402
def test_manifest_has_unique_rtsp_identities_and_valid_sources(monkeypatch):
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", "phase2a-test-master-secret-0123456789")
    cameras = load_cameras()
    assert len(cameras) == 12
    assert len({camera["stream"]["path"] for camera in cameras}) == 12
    assert {camera["stream"]["compat_path"] for camera in cameras} == {f"camera{number:02d}/stream1" for number in range(1, 13)}
    assert len({camera_username(camera) for camera in cameras}) == 12
    assert len({camera_password(camera) for camera in cameras}) == 12
    assert len({camera_password(camera, "publisher") for camera in cameras}) == 12
    assert control_api_password() not in {camera_password(camera) for camera in cameras}
    assert all(camera["stream"]["width"] > 0 and camera["stream"]["fps"] > 0 for camera in cameras)


def test_anonymous_vulnerable_streams_are_opt_in(monkeypatch):
    master = "phase2a-test-master-secret-0123456789"
    secure_config = build_config(master)
    assert not any(user["user"] == "any" and any(rule["action"] == "read" for rule in user["permissions"]) for user in secure_config["authInternalUsers"])
    assert all(camera["stream"]["compat_path"] in secure_config["paths"] for camera in load_cameras())

    vulnerable_config = build_config(master, enable_vulnerable=True)
    anonymous = next(user for user in vulnerable_config["authInternalUsers"] if user["user"] == "any" and any(rule["action"] == "read" for rule in user["permissions"]))
    assert "cam-03/stream1" not in anonymous["permissions"][0]["path"]
    assert "cam-01/stream1" in anonymous["permissions"][0]["path"]


def test_offline_camera_ids_are_not_published():
    cameras = load_cameras()
    selected = configured_cameras(cameras, "CAM-03, cam-11")
    assert len(selected) == 10
    assert {camera["device_id"] for camera in selected}.isdisjoint({"CAM-03", "CAM-11"})


def test_ffmpeg_source_draws_camera_identity_timestamp_and_scene():
    camera = next(camera for camera in load_cameras() if camera["device_id"] == "CAM-01")
    command = ffmpeg_command(camera, "ffmpeg", "phase2a-test-master-secret-0123456789", "127.0.0.1", 8554)
    source_filter = command[command.index("-vf") + 1]
    assert camera["stream"]["pattern"] == "cctv_hallway"
    assert "CAM-01 | North entrance" in source_filter
    assert "%{localtime}" in source_filter
    assert "drawbox" in source_filter
