from fastapi.testclient import TestClient

from app.main import app
from app.video import make_frame


def test_health():
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["network_emulation"] == "not_implemented"
    assert response.json()["rtsp_status"] == "not_configured"


def test_seeded_inventory_has_twelve_unique_devices():
    with TestClient(app) as client:
        response = client.get("/api/cameras")
    cameras = response.json()
    assert response.status_code == 200
    assert len(cameras) == 12
    assert len({camera["ip_address"] for camera in cameras}) == 12
    assert len({camera["mac_address"] for camera in cameras}) == 12
    assert {camera["vlan"] for camera in cameras} == {10, 20}
    assert all(camera["rtsp_status"] == "not_configured" for camera in cameras)
    assert all(camera["rtsp_url"] is None for camera in cameras)
    secure = {camera["id"] for camera in cameras if camera["profile"] == "secure"}
    assert secure == {"CAM-03", "CAM-08", "CAM-11"}
    assert next(camera for camera in cameras if camera["id"] == "CAM-03")["rtsp_requires_auth"] is True


def test_overview_does_not_present_unimplemented_findings_or_labs_as_zero():
    with TestClient(app) as client:
        response = client.get("/api/overview")
    overview = response.json()
    assert response.status_code == 200
    assert overview["active_labs"] is None
    assert overview["security_findings"] is None
    assert overview["vulnerable_profiles"] == 9


def test_rtsp_url_uses_configured_public_base(monkeypatch):
    monkeypatch.setenv("RTSP_PUBLIC_BASE_URL", "rtsp://localhost:8554/")
    monkeypatch.setenv("MEDIAMTX_HLS_URL", "http://mediamtx:8888")
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", "api-test-master-secret-at-least-32-chars")
    with TestClient(app) as client:
        response = client.get("/api/cameras/CAM-03")
    camera = response.json()
    assert response.status_code == 200
    assert camera["rtsp_url"] == "rtsp://localhost:8554/cam-03/stream1"
    assert camera["rtsp_compat_url"] == "rtsp://localhost:8554/camera03/stream1"
    assert camera["rtsp_requires_auth"] is True
    assert camera["rtsp_username"] == "viewer-cam-03"
    assert camera["hls_url"] == "/api/cameras/CAM-03/hls/index.m3u8"
    assert "hls_authorization" not in camera
    assert (camera["stream_width"], camera["stream_height"], camera["stream_fps"]) == (800, 450, 6)
    assert camera["onvif_xaddr"] is None
    assert camera["onvif_status"] == "not_configured"
    assert camera["stream_control_available"] is False


def test_stream_control_requires_local_dashboard_origin(monkeypatch):
    monkeypatch.delenv("STREAM_CONTROL_URL", raising=False)
    with TestClient(app) as client:
        rejected = client.post("/api/cameras/CAM-01/stream/stop")
        unavailable = client.post("/api/cameras/CAM-01/stream/stop", headers={"Origin": "http://localhost:8080"})
    assert rejected.status_code == 403
    assert unavailable.status_code == 503


def test_camera_feed_frame_is_valid_jpeg():
    frame = make_frame("CAM-01", "North entrance", 0)
    assert frame.startswith(b"\xff\xd8")
    assert frame.endswith(b"\xff\xd9")
