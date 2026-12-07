from app.camera_config import load_cameras
from app.stream_models import StreamConfiguration, StreamStatus


def test_stream_config_and_status_models_are_associated_by_camera_id():
    cameras = load_cameras()
    configs = {camera["device_id"]: StreamConfiguration.model_validate(camera["stream"]) for camera in cameras}
    assert len(configs) == 12
    assert configs["CAM-01"].path == "cam-01/stream1"
    assert configs["CAM-01"].compat_path == "camera01/stream1"
    assert (configs["CAM-03"].width, configs["CAM-03"].height, configs["CAM-03"].fps) == (800, 450, 6)

    status = StreamStatus(rtsp="offline", hls="offline")
    assert status.model_dump() == {"rtsp": "offline", "hls": "offline"}
