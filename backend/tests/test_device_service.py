from fastapi.testclient import TestClient

from app.device_service import app, store
from app.camera_config import device_management_password, device_management_username


MASTER = "device-http-test-master-secret-0123456789"


def auth(device_id):
    return device_management_username(device_id), device_management_password(device_id, MASTER)


def test_http_device_information_config_and_service_profile_authentication(monkeypatch):
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
    store.set_credentials("CAM-01", *auth("CAM-01"))
    store.set_credentials("CAM-02", *auth("CAM-02"))
    store.set_credentials("CAM-04", *auth("CAM-04"))
    store.set_credentials("CAM-08", *auth("CAM-08"))

    with TestClient(app) as client:
        unauthorized = client.get("/devices/CAM-01/device/info")
        first = client.get("/devices/CAM-01/device/info", auth=auth("CAM-01"))
        second = client.get("/devices/CAM-02/device/info", auth=auth("CAM-02"))
        wrong_device_password = client.get("/devices/CAM-01/device/info", auth=auth("CAM-02"))
        anonymous_misconfigured = client.get("/devices/CAM-05/device/info")
        anonymous_write = client.put("/devices/CAM-05/device/config", json={"hostname": "changed"})
        secure_http = client.get("/devices/CAM-08/device/info", auth=auth("CAM-08"))
        configured = client.put("/devices/CAM-01/device/config", auth=auth("CAM-01"), json={"hostname": "north-gate"})
        reread = client.get("/devices/CAM-01/device/config", auth=auth("CAM-01"))
        events = client.get("/devices/CAM-01/events?after_id=0", auth=auth("CAM-01"))
    with TestClient(app, base_url="https://device.test") as tls_client:
        legacy_tls = tls_client.get("/devices/CAM-04/device/info", auth=auth("CAM-04"))

    assert unauthorized.status_code == 401
    assert first.status_code == second.status_code == 200
    assert first.json()["profile_id"] == "generic_ip_camera"
    assert second.json()["device_id"] == "CAM-02"
    assert wrong_device_password.status_code == 401
    assert anonymous_misconfigured.status_code == 401
    assert anonymous_write.status_code == 401
    assert legacy_tls.status_code == 503
    assert secure_http.status_code == 503
    assert "RangeCam" in first.headers["server"]
    assert configured.status_code == 200
    assert reread.json()["settings"]["hostname"] == "north-gate"
    assert any(event["event_type"] == "configuration_changed" for event in events.json())


def test_device_restart_and_service_state_are_isolated():
    store.set_credentials("CAM-01", *auth("CAM-01"))
    store.set_credentials("CAM-02", *auth("CAM-02"))
    store.set_credentials("CAM-03", *auth("CAM-03"))
    store.set_services("CAM-01", {"http": False})
    store.set_connected("CAM-02", False)
    try:
        with TestClient(app) as client:
            disabled = client.get("/devices/CAM-01/device/info", auth=auth("CAM-01"))
            disconnected = client.get("/devices/CAM-02/device/info", auth=auth("CAM-02"))
            active_peer = client.get("/devices/CAM-03/device/info", auth=auth("CAM-03"))
        assert disabled.status_code == 503
        assert disconnected.status_code == 503
        assert active_peer.status_code == 200
    finally:
        store.set_services("CAM-01", {"http": True})
        store.set_connected("CAM-02", True)


def test_device_time_sync_and_credentials_change_persist():
    store.set_credentials("CAM-03", *auth("CAM-03"))
    with TestClient(app) as client:
        before = client.get("/devices/CAM-03/device/time", auth=auth("CAM-03"))
        synced = client.put("/devices/CAM-03/device/time", auth=auth("CAM-03"), json={"device_time": "2026-12-08T03:04:05Z", "ntp_server": "ntp.example.test"})
        credential_change = client.put("/devices/CAM-03/device/config", auth=auth("CAM-03"), json={"timezone": "Asia/Yangon"})
        updated_time = client.get("/devices/CAM-03/device/time", auth=auth("CAM-03"))
    assert before.status_code == synced.status_code == credential_change.status_code == updated_time.status_code == 200
    assert synced.json()["ntp_server"] == "ntp.example.test"
    assert updated_time.json()["timezone"] == "Asia/Yangon"
