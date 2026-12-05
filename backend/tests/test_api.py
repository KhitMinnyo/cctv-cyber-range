from fastapi.testclient import TestClient

from app.main import app
from app.video import make_frame


def test_health():
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["network_emulation"] == "not_implemented"


def test_seeded_inventory_has_twelve_unique_devices():
    with TestClient(app) as client:
        response = client.get("/api/cameras")
    cameras = response.json()
    assert response.status_code == 200
    assert len(cameras) == 12
    assert len({camera["ip_address"] for camera in cameras}) == 12
    assert len({camera["mac_address"] for camera in cameras}) == 12
    assert {camera["vlan"] for camera in cameras} == {10, 20}


def test_overview_does_not_present_unimplemented_findings_or_labs_as_zero():
    with TestClient(app) as client:
        response = client.get("/api/overview")
    overview = response.json()
    assert response.status_code == 200
    assert overview["active_labs"] is None
    assert overview["security_findings"] is None
    assert overview["vulnerable_profiles"] == 9


def test_camera_feed_frame_is_valid_jpeg():
    frame = make_frame("CAM-01", "North entrance", 0)
    assert frame.startswith(b"\xff\xd8")
    assert frame.endswith(b"\xff\xd9")
