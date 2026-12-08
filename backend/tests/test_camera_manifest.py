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


def test_anonymous_rtsp_requires_runtime_scenario_authentication(monkeypatch):
    master = "phase2a-test-master-secret-0123456789"
    secure_config = build_config(master)
    assert not any(user["user"] == "any" and any(rule["action"] == "read" for rule in user["permissions"]) for user in secure_config["authInternalUsers"])
    assert all(camera["stream"]["compat_path"] in secure_config["paths"] for camera in load_cameras())

    callback_config = build_config(master, "http://device-emulator:8092/internal/media-auth/scenario-token")
    assert callback_config["authMethod"] == "http"
    assert callback_config["authHTTPAddress"].endswith("/scenario-token")
    assert not any(user["user"] == "any" for user in callback_config["authInternalUsers"])


def test_offline_camera_ids_are_not_published():
    cameras = load_cameras()
    selected = configured_cameras(cameras, "CAM-03, cam-11")
    assert len(selected) == 10
    assert {camera["device_id"] for camera in selected}.isdisjoint({"CAM-03", "CAM-11"})


def test_ffmpeg_source_publishes_configured_camera_scene():
    from scenes import scene_for_camera

    camera = next(camera for camera in load_cameras() if camera["device_id"] == "CAM-01")
    command = ffmpeg_command(camera, "ffmpeg", "phase2a-test-master-secret-0123456789", "127.0.0.1", 8554)
    scene_path = Path(command[command.index("-i") + 1])
    assert camera["stream"]["pattern"] == "cctv_hallway"
    assert scene_for_camera(camera)["label"] == "NORTH ENTRANCE"
    if scene_path.suffix == ".gif":
        assert scene_path.name == "cam-01-scene.gif"
        assert "-framerate" in command
        assert command[command.index("-framerate") + 1] == str(camera["stream"]["fps"])
    else:
        assert scene_path.name == "entrance-01.mp4"
        assert "-framerate" not in command
    assert command[command.index("-c:v") + 1] == "libx264"
    assert command[-1].endswith(camera["stream"]["path"])
