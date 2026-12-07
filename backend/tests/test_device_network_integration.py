import base64
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from app.camera_config import device_management_password, device_management_username
from app.device_store import DeviceBehaviorStore

ROOT = Path(__file__).resolve().parents[2]
MASTER = "device-network-integration-master-secret-0123456789"


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request(url, device_id, method="GET", payload=None, context=None):
    token = base64.b64encode(f"{device_management_username(device_id)}:{device_management_password(device_id, MASTER)}".encode()).decode()
    data = payload.encode() if isinstance(payload, str) else payload
    headers = {"Authorization": f"Basic {token}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    return urlopen(Request(url, data=data, headers=headers, method=method), context=context, timeout=3)


@pytest.mark.skipif(not shutil.which("openssl"), reason="OpenSSL is required to generate the local synthetic TLS certificate")
def test_independent_http_https_clients_observe_profile_and_lifecycle_behavior(tmp_path):
    http_port, https_port = available_port(), available_port()
    database = tmp_path / "device-state.sqlite3"
    cert = tmp_path / "device.crt"
    key = tmp_path / "device.key"
    log = (tmp_path / "device-service.log").open("w+")
    env = os.environ.copy()
    env.update({
        "CAMERA_CONFIG_DIR": str(ROOT / "config"),
        "DEVICE_STATE_PATH": str(database),
        "RTSP_CREDENTIAL_MASTER": MASTER,
        "DEVICE_HTTP_PORT": str(http_port),
        "DEVICE_HTTPS_PORT": str(https_port),
        "DEVICE_HTTP_PUBLIC_BASE_URL": f"http://127.0.0.1:{http_port}",
        "DEVICE_HTTPS_PUBLIC_BASE_URL": f"https://127.0.0.1:{https_port}",
        "DEVICE_TLS_CERT": str(cert),
        "DEVICE_TLS_KEY": str(key),
    })
    service = subprocess.Popen([sys.executable, "-m", "app.device_service"], cwd=ROOT / "backend", env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(100):
            if service.poll() is not None:
                pytest.fail(f"Device behavior service exited: {(tmp_path / 'device-service.log').read_text()}")
            try:
                with urlopen(f"http://127.0.0.1:{http_port}/health", timeout=0.2) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("Device behavior HTTP listener did not become ready")

        state = DeviceBehaviorStore(database, master=MASTER)
        base_http = f"http://127.0.0.1:{http_port}/devices"
        base_https = f"https://127.0.0.1:{https_port}/devices"
        tls = ssl._create_unverified_context()

        with request(f"{base_http}/CAM-04/device/info", "CAM-04") as response:
            legacy = response.read().decode()
            assert "legacy_ip_camera" in legacy
            assert "RangeLegacy" in response.headers["Server"]
        with request(f"{base_http}/CAM-04/health", "CAM-04") as response:
            assert json.load(response)["status"] == "online"
        with pytest.raises(HTTPError) as secure_over_http:
            request(f"{base_http}/CAM-08/device/info", "CAM-08")
        assert secure_over_http.value.code == 503
        with request(f"{base_https}/CAM-08/device/info", "CAM-08", context=tls) as response:
            secure = response.read().decode()
            assert "secure_ip_camera" in secure
        for device_id, profile_id in (("CAM-01", "generic_ip_camera"), ("CAM-03", "onvif_camera"), ("CAM-02", "ptz_camera")):
            with request(f"{base_http}/{device_id}/device/info", device_id) as response:
                information = json.load(response)
            assert information["profile_id"] == profile_id
            if device_id == "CAM-02":
                assert "ptz" in information["capabilities"]
        with request(f"{base_http}/CAM-05/device/info", "CAM-05") as response:
            assert "misconfigured_camera" in response.read().decode()
        with pytest.raises(HTTPError) as tls_disabled_for_legacy:
            request(f"{base_https}/CAM-04/device/info", "CAM-04", context=tls)
        assert tls_disabled_for_legacy.value.code == 503

        state.set_services("CAM-04", {"http": False})
        with pytest.raises(HTTPError) as disabled:
            request(f"{base_http}/CAM-04/device/info", "CAM-04")
        assert disabled.value.code == 503
        state.set_services("CAM-04", {"http": True})
        state.set_connected("CAM-02", False)
        with pytest.raises(HTTPError) as disconnected:
            request(f"{base_http}/CAM-02/device/info", "CAM-02")
        assert disconnected.value.code == 503
        state.set_connected("CAM-02", True)

        state.restart("CAM-02", 1)
        with pytest.raises(HTTPError) as restarting:
            request(f"{base_http}/CAM-02/device/info", "CAM-02")
        assert restarting.value.code == 503
        time.sleep(1.1)
        with request(f"{base_http}/CAM-02/device/info", "CAM-02") as response:
            assert response.status == 200

        with request(f"{base_https}/NVR-01/device/info", "NVR-01", context=tls) as response:
            nvr_info = json.load(response)
            assert nvr_info["device_type"] == "nvr"

        state.add_event("CAM-01", "integration_notice", {"source": "independent-client-test"})
        with request(f"{base_http}/CAM-01/events/stream?after_id=0", "CAM-01") as response:
            event_lines = [response.readline().decode().strip() for _ in range(3)]
        assert any("event: integration_notice" in line for line in event_lines)
    finally:
        service.terminate()
        try:
            service.wait(timeout=8)
        except subprocess.TimeoutExpired:
            service.kill()
            service.wait()
        log.close()
