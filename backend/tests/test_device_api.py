import copy

from fastapi.testclient import TestClient

import app.main as main
from app.device_store import DeviceBehaviorStore


def local_origin():
    return {"Origin": "http://localhost:8080"}


def test_device_admin_api_lists_profiles_changes_credentials_and_services(monkeypatch, tmp_path):
    store = DeviceBehaviorStore(tmp_path / "devices.sqlite3", master="device-api-test-master-secret-0123456789")
    monkeypatch.setattr(main, "device_store", store)
    stream_actions = []
    monkeypatch.setattr(main, "control_camera_stream", lambda device_id, action: stream_actions.append((device_id, action)) or {"state": action})

    with TestClient(main.app) as client:
        devices = client.get("/api/devices")
        assert devices.status_code == 200 and len(devices.json()) == 13
        assert next(device for device in devices.json() if device["device_id"] == "CAM-02")["profile_id"] == "ptz_camera"
        assert next(device for device in devices.json() if device["device_id"] == "NVR-01")["device_kind"] == "nvr"
        rejected = client.put("/api/devices/CAM-01/config", json={"hostname": "new-host"})
        updated = client.put("/api/devices/CAM-01/config", headers=local_origin(), json={"hostname": "north-gate"})
        credentials = client.put("/api/devices/CAM-01/credentials", headers=local_origin(), json={"username": "operator1", "password": "correct-horse-battery-7"})
        services = client.put("/api/devices/CAM-01/services", headers=local_origin(), json={"services": {"rtsp": False, "http": False}})
        camera = client.get("/api/cameras/CAM-01")

    assert rejected.status_code == 403
    assert updated.status_code == credentials.status_code == services.status_code == 200
    assert credentials.json()["credential_username"] == "operator1"
    assert "correct-horse-battery-7" not in credentials.text
    assert services.json()["services"]["rtsp"] is False
    assert camera.json()["device_profile"] == "generic_ip_camera"
    assert camera.json()["device_services"]["http"] is False
    assert stream_actions == [("CAM-01", "stop")]
    assert store.get("CAM-02")["services"]["rtsp"] is True


def test_device_network_disconnect_and_reconnect_are_per_device(monkeypatch, tmp_path):
    store = DeviceBehaviorStore(tmp_path / "devices.sqlite3", master="device-api-test-master-secret-0123456789")
    monkeypatch.setattr(main, "device_store", store)
    stream_actions = []
    monkeypatch.setattr(main, "control_camera_stream", lambda device_id, action: stream_actions.append((device_id, action)) or {"state": action})

    with TestClient(main.app) as client:
        disconnected = client.post("/api/devices/CAM-06/network/disconnect", headers=local_origin())
        offline_status = client.get("/api/devices/CAM-06").json()["status"]
        peer_status = client.get("/api/devices/CAM-05").json()["status"]
        reconnected = client.post("/api/devices/CAM-06/network/connect", headers=local_origin())

    assert disconnected.status_code == reconnected.status_code == 200
    assert offline_status == "disconnected"
    assert peer_status == "online"
    assert stream_actions == [("CAM-06", "stop"), ("CAM-06", "start")]


def test_profile_lifecycle_export_import_and_events_are_persistent(monkeypatch, tmp_path):
    store = DeviceBehaviorStore(tmp_path / "devices.sqlite3", master="device-api-test-master-secret-0123456789")
    monkeypatch.setattr(main, "device_store", store)
    stream_actions = []
    monkeypatch.setattr(main, "control_camera_stream", lambda device_id, action: stream_actions.append((device_id, action)) or {"state": action})
    monkeypatch.setattr(main, "_finish_device_restart", lambda device_id, delay: stream_actions.append((device_id, "restart-finished")))

    with TestClient(main.app) as client:
        profile = client.put("/api/devices/CAM-04/profile", headers=local_origin(), json={"profile_id": "secure_ip_camera"})
        assert profile.status_code == 200
        assert profile.json()["services"]["https"] is True
        assert profile.json()["services"]["http"] is False

        restarted = client.post("/api/devices/CAM-04/restart", headers=local_origin(), json={"duration_seconds": 1})
        assert restarted.status_code == 202
        assert restarted.json()["status"] == "restarting"
        events = client.get("/api/devices/CAM-04/events").json()
        assert any(event["event_type"] == "profile_changed" for event in events)
        assert any(event["event_type"] == "restart_started" for event in events)

        exported = client.get("/api/devices/export")
        document = copy.deepcopy(exported.json())
        document["devices"][0]["settings"]["hostname"] = "imported-host"
        imported = client.post("/api/devices/import", headers=local_origin(), json=document)
        assert imported.status_code == 200
        assert next(device for device in imported.json()["devices"] if device["device_id"] == "CAM-01")["settings"]["hostname"] == "imported-host"

    assert ("CAM-04", "stop") in stream_actions
    assert ("CAM-04", "restart-finished") in stream_actions
