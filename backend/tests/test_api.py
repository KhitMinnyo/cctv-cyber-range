from fastapi.testclient import TestClient

from app.main import app
from app.video import make_frame


def test_health():
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_seeded_inventory_has_twelve_unique_devices():
    with TestClient(app) as client:
        response = client.get("/api/cameras")
    cameras = response.json()
    assert response.status_code == 200
    assert len(cameras) == 12
    assert len({camera["ip_address"] for camera in cameras}) == 12
    assert len({camera["mac_address"] for camera in cameras}) == 12
    assert {camera["vlan"] for camera in cameras} == {10, 20}


def test_camera_feed_frame_is_valid_jpeg():
    frame = make_frame("CAM-01", "North entrance", 0)
    assert frame.startswith(b"\xff\xd8")
    assert frame.endswith(b"\xff\xd9")
