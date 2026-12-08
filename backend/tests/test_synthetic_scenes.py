import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "streaming"))
sys.path.insert(0, str(ROOT / "config"))

from camera_manifest import load_cameras  # noqa: E402
from publisher import ffmpeg_command  # noqa: E402
from scenes import SCENE_PRESETS, scene_for_camera  # noqa: E402


def test_all_cameras_use_unique_scene_presets_and_have_visual_motion():
    cameras = load_cameras()
    assert len(cameras) == 12
    scenes = [scene_for_camera(camera) for camera in cameras]
    assert {scene["name"] for scene in scenes} == set(SCENE_PRESETS)
    for camera, scene in zip(cameras, scenes):
        command = ffmpeg_command(camera, "ffmpeg", "a" * 32, "mediamtx", 8554)
        filters = command[command.index("-vf") + 1]
        assert scene["wall"] in filters
        assert scene["floor"] in filters
        assert "MOTION" in filters and scene["label"] in filters
        assert "mod(t*0.075" in filters
        assert "noise=alls=3" in filters
        assert command[command.index("-i") + 1].startswith("color=c=0x26332c")
        assert command[-1].endswith(camera["stream"]["path"])


def test_unknown_pattern_fallback_is_deterministic_per_camera():
    camera = {"device_id": "CAM-12", "stream": {"pattern": "unknown"}}
    assert scene_for_camera(camera) == scene_for_camera(camera)
