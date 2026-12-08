import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import pytest
from fastapi.testclient import TestClient

import app.main as main
import app.security_scenarios as scenario_module
from app.device_store import DeviceBehaviorStore
from app.security_scenarios import SecurityScenarioEngine

ROOT = Path(__file__).resolve().parents[2]
MASTER = "security-scenario-http-master-secret-0123456789"
ORIGIN = {"Origin": "http://localhost:8080"}


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def activate(client, slug, device_id, **configuration):
    return client.post(
        f"/api/security/scenarios/{slug}/activate",
        headers=ORIGIN,
        json={"device_id": device_id, "configuration": configuration},
    )


def deactivate(client, slug, device_id):
    return client.post(
        f"/api/security/scenarios/{slug}/deactivate",
        headers=ORIGIN,
        json={"device_id": device_id},
    )


def verify(client, slug, device_id):
    return client.post(
        f"/api/security/scenarios/{slug}/verify",
        headers=ORIGIN,
        json={"device_id": device_id},
    )


def test_anonymous_rtsp_scenario_requires_media_auth_callback(monkeypatch, tmp_path):
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
    monkeypatch.setenv("ENABLE_SECURITY_SCENARIOS", "true")
    monkeypatch.setenv("SCENARIO_LAB_ISOLATION_ACK", "ISOLATED_LOOPBACK_LAB")
    monkeypatch.setenv("SCENARIO_LAB_ID", "scenario-precondition-test")
    monkeypatch.setenv("MEDIA_AUTH_CALLBACK_ENABLED", "false")
    store = DeviceBehaviorStore(tmp_path / "device-state.sqlite3", master=MASTER)

    with pytest.raises(ValueError, match="external-auth callback"):
        SecurityScenarioEngine(store).activate("anonymous-rtsp", "CAM-01")


def test_http_scenarios_are_explicit_real_verified_and_resettable(tmp_path, monkeypatch):
    state_path = tmp_path / "device-state.sqlite3"
    http_port = available_port()
    monkeypatch.setenv("RTSP_CREDENTIAL_MASTER", MASTER)
    monkeypatch.setenv("DEVICE_STATE_PATH", str(state_path))
    monkeypatch.setenv("DEVICE_EMULATOR_INTERNAL_URL", f"http://127.0.0.1:{http_port}")
    monkeypatch.setenv("DEVICE_HTTP_PUBLIC_BASE_URL", f"http://127.0.0.1:{http_port}")
    monkeypatch.setenv("NVR_RETENTION_DAYS", "11")
    monkeypatch.setenv("NVR_MAX_STORAGE_BYTES", "123456789")
    monkeypatch.setenv("ENABLE_SECURITY_SCENARIOS", "false")
    monkeypatch.setenv("SCENARIO_LAB_ISOLATION_ACK", "")
    monkeypatch.setenv("SCENARIO_LAB_ID", "")

    store = DeviceBehaviorStore(state_path, master=MASTER)
    monkeypatch.setattr(main, "device_store", store)
    manager = SecurityScenarioEngine(store)
    monkeypatch.setattr(main, "security_scenarios", manager)
    monkeypatch.setattr(scenario_module, "nvr_json", lambda *args, **kwargs: {"service": "ready"})

    with TestClient(main.app) as disabled_client:
        disabled = disabled_client.post("/api/security/scenarios/default-credentials/activate", json={"device_id": "CAM-01"}, headers=ORIGIN)
        assert disabled.status_code == 403
    monkeypatch.setenv("ENABLE_SECURITY_SCENARIOS", "true")
    monkeypatch.setenv("SCENARIO_LAB_ISOLATION_ACK", "ISOLATED_LOOPBACK_LAB")
    monkeypatch.setenv("SCENARIO_LAB_ID", "scenario-http-tests")

    service_log = (tmp_path / "scenario-device.log").open("w+")
    service = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.device_service:app", "--host", "127.0.0.1", "--port", str(http_port)],
        cwd=ROOT / "backend",
        env=os.environ.copy(),
        stdout=service_log,
        stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(100):
            if service.poll() is not None:
                pytest.fail(f"Device service exited: {(tmp_path / 'scenario-device.log').read_text()}")
            try:
                from urllib.request import urlopen

                with urlopen(f"http://127.0.0.1:{http_port}/health", timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("Device HTTP service did not become ready")

        with TestClient(main.app) as client:
            default_run = activate(client, "default-credentials", "CAM-01")
            assert default_run.status_code == 200
            vulnerable = verify(client, "default-credentials", "CAM-01")
            assert vulnerable.status_code == 200 and vulnerable.json()["status"] == "verified_vulnerable"
            assert vulnerable.json()["evidence"]["status_code"] == 200
            assert len(vulnerable.json()["findings"]["findings"]) == 1
            assert deactivate(client, "default-credentials", "CAM-01").status_code == 200
            remediated = verify(client, "default-credentials", "CAM-01")
            assert remediated.status_code == 200 and remediated.json()["status"] == "remediated"
            assert client.get("/api/findings?device_id=CAM-01&status=verified").json() == []

            assert activate(client, "weak-authentication", "CAM-02").status_code == 200
            weak_auth = verify(client, "weak-authentication", "CAM-02")
            assert weak_auth.json()["status"] == "verified_vulnerable"
            assert deactivate(client, "weak-authentication", "CAM-02").status_code == 200
            assert verify(client, "weak-authentication", "CAM-02").json()["status"] == "remediated"

            assert activate(client, "information-disclosure", "CAM-03").status_code == 200
            disclosure = verify(client, "information-disclosure", "CAM-03")
            assert disclosure.json()["status"] == "verified_vulnerable"
            assert disclosure.json()["evidence"]["firmware_disclosed"] is True
            deactivate(client, "information-disclosure", "CAM-03")
            assert verify(client, "information-disclosure", "CAM-03").json()["status"] == "remediated"

            baseline_hostname = store.get("CAM-04")["settings"]["hostname"]
            assert activate(client, "weak-device-configuration", "CAM-04").status_code == 200
            weak_config = verify(client, "weak-device-configuration", "CAM-04")
            assert weak_config.json()["status"] == "verified_vulnerable", weak_config.json()
            assert weak_config.json()["evidence"]["readback_matches"] is True
            assert deactivate(client, "weak-device-configuration", "CAM-04").status_code == 200
            assert store.get("CAM-04")["settings"]["hostname"] == baseline_hostname
            assert verify(client, "weak-device-configuration", "CAM-04").json()["status"] == "remediated"

            assert activate(client, "insecure-http-management", "CAM-08").status_code == 200
            insecure_http = verify(client, "insecure-http-management", "CAM-08")
            assert insecure_http.json()["status"] == "verified_vulnerable"
            deactivate(client, "insecure-http-management", "CAM-08")
            assert verify(client, "insecure-http-management", "CAM-08").json()["status"] == "remediated"

            assert store.set_services("CAM-01", {"http": False})["services"]["http"] is False
            assert activate(client, "exposed-unnecessary-service", "CAM-01", service="http").status_code == 200
            exposed = verify(client, "exposed-unnecessary-service", "CAM-01")
            assert exposed.json()["status"] == "verified_vulnerable"
            deactivate(client, "exposed-unnecessary-service", "CAM-01")
            assert verify(client, "exposed-unnecessary-service", "CAM-01").json()["status"] == "remediated"
            store.set_services("CAM-01", {"http": True})

            assert activate(client, "insecure-nvr-configuration", "NVR-01").status_code == 200
            insecure_nvr = verify(client, "insecure-nvr-configuration", "NVR-01")
            assert insecure_nvr.json()["status"] == "verified_vulnerable"
            assert insecure_nvr.json()["evidence"]["nvr_configuration_disclosed"] is True
            deactivate(client, "insecure-nvr-configuration", "NVR-01")
            assert verify(client, "insecure-nvr-configuration", "NVR-01").json()["status"] == "remediated"

            blocked = activate(client, "incorrect-vlan-segmentation", "CAM-01")
            assert blocked.status_code == 409
            blocked_verification = verify(client, "incorrect-vlan-segmentation", "CAM-01")
            assert blocked_verification.status_code == 200
            assert blocked_verification.json()["status"] == "blocked"
            assert blocked_verification.json()["verified"] is False
            catalog = client.get("/api/security/scenarios?device_id=CAM-01")
            assert catalog.status_code == 200 and catalog.json()["activation_enabled"] is True
            assert all(isinstance(item["runtime_capable"], bool) for item in catalog.json()["scenarios"])
    finally:
        service.terminate()
        try:
            service.wait(timeout=8)
        except subprocess.TimeoutExpired:
            service.kill()
            service.wait()
        service_log.close()
