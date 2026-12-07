from email.message import Message
from io import BytesIO

from fastapi.testclient import TestClient

import app.main as main
from app.main import app


def test_camera_inventory_exposes_actual_recorder_state(monkeypatch):
    monkeypatch.setattr(main, "nvr_camera_states", lambda: {
        "CAM-01": {"state": "recording", "policy": {"mode": "continuous"}},
    })
    with TestClient(app) as client:
        camera = client.get("/api/cameras/CAM-01").json()
    assert camera["recording"] is True
    assert camera["recording_state"] == "recording"
    assert camera["recording_policy"] == "continuous"


def test_nvr_policy_update_requires_local_dashboard_origin(monkeypatch):
    monkeypatch.setattr(main, "nvr_json", lambda *args: {"mode": "continuous"})
    with TestClient(app) as client:
        rejected = client.put("/api/nvr/cameras/CAM-01/policy", json={"mode": "continuous"})
        accepted = client.put(
            "/api/nvr/cameras/CAM-01/policy",
            headers={"Origin": "http://localhost:8080"},
            json={"mode": "continuous"},
        )
    assert rejected.status_code == 403
    assert accepted.status_code == 200


def test_nvr_playback_proxy_preserves_byte_ranges(monkeypatch):
    response_headers = Message()
    response_headers["Content-Type"] = "video/mp4"
    response_headers["Content-Length"] = "4"
    response_headers["Content-Range"] = "bytes 0-3/100"
    response_headers["Accept-Ranges"] = "bytes"
    response = BytesIO(b"data")
    response.headers = response_headers
    response.status = 206
    captured = {}

    def fake_open(path, method="GET", payload=None, extra_headers=None):
        captured.update(path=path, headers=extra_headers)
        return response

    monkeypatch.setattr(main, "open_nvr", fake_open)
    recording_id = "a" * 32
    with TestClient(app) as client:
        proxied = client.get(f"/api/nvr/recordings/{recording_id}/media", headers={"Range": "bytes=0-3"})
    assert captured == {"path": f"/recordings/{recording_id}/media", "headers": {"Range": "bytes=0-3"}}
    assert proxied.status_code == 206
    assert proxied.headers["content-range"] == "bytes 0-3/100"
    assert proxied.content == b"data"
