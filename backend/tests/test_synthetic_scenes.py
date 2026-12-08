import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "streaming"))
sys.path.insert(0, str(ROOT / "config"))

from camera_manifest import load_cameras  # noqa: E402
from publisher import ffmpeg_command  # noqa: E402
from scenes import SCENE_PRESETS, scene_for_camera  # noqa: E402


def test_all_cameras_use_unique_scene_presets_and_have_visual_motion(tmp_path, monkeypatch):
    from PIL import Image
    from publisher import scene_loop_path

    monkeypatch.setenv("SCENE_CACHE_DIR", str(tmp_path))
    cameras = load_cameras()
    scenes = [scene_for_camera(camera) for camera in cameras]
    assert len(cameras) == 12
    assert {scene["name"] for scene in scenes} == set(SCENE_PRESETS)
    for camera, scene in zip(cameras, scenes):
        path = scene_loop_path(camera)
        assert path.is_file()
        with Image.open(path) as loop:
            assert loop.size == (camera["stream"]["width"], camera["stream"]["height"])
            assert loop.n_frames == camera["stream"]["fps"] * 2
            loop.seek(0)
            first_frame = loop.convert("RGB").copy()
            loop.seek(1)
            assert first_frame.tobytes() != loop.convert("RGB").tobytes()
        command = ffmpeg_command(camera, "ffmpeg", "a" * 32, "mediamtx", 8554, path)
        assert "-stream_loop" in command and "-1" in command
        assert command[command.index("-framerate") + 1] == str(camera["stream"]["fps"])
        assert command[command.index("-i") + 1] == str(path)
        assert command[-1].endswith(camera["stream"]["path"])


def test_unknown_pattern_fallback_is_deterministic_per_camera():
    camera = {"device_id": "CAM-12", "stream": {"pattern": "unknown"}}
    assert scene_for_camera(camera) == scene_for_camera(camera)
