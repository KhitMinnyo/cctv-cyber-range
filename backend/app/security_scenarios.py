import base64
import hashlib
import json
import os
import subprocess
import ssl
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from fastapi import HTTPException

from .camera_config import camera_by_id, camera_password, camera_username
from .device_store import DeviceBehaviorStore
from .nvr_client import nvr_json
from .streaming import rtsp_statuses


CATALOG_PATH = Path(os.getenv("CAMERA_CONFIG_DIR", Path(__file__).resolve().parents[2] / "config")) / "security_scenarios.json"
DEFAULT_CREDENTIALS = {"username": "admin", "password": "admin123"}
WEAK_CREDENTIALS = {"username": "operator", "password": "camera1"}
ISOLATION_ACK = "ISOLATED_LOOPBACK_LAB"


class SecurityScenarioEngine:
    def __init__(self, store: DeviceBehaviorStore):
        self.store = store
        document = json.loads(CATALOG_PATH.read_text())
        self.scenarios = {scenario["slug"]: scenario for scenario in document["scenarios"]}

    @staticmethod
    def runtime_enabled():
        return (
            os.getenv("ENABLE_SECURITY_SCENARIOS", "false").lower() == "true"
            and os.getenv("SCENARIO_LAB_ISOLATION_ACK", "") == ISOLATION_ACK
            and bool(os.getenv("SCENARIO_LAB_ID", "").strip())
        )

    @property
    def scope_id(self):
        return os.getenv("SCENARIO_LAB_ID", "")

    def catalog(self, device_id=None):
        latest_by_key = {}
        for run in self.store.scenario_runs(device_id):
            latest_by_key.setdefault((run["device_id"], run["scenario_id"]), run)
        active_device_ids = {run["device_id"] for run in self.store.active_scenarios(device_id)}
        runtime_enabled = self.runtime_enabled()
        results = []
        device_ids = [device_id.upper()] if device_id else [device["device_id"] for device in self.store.list()]
        for scenario in self.scenarios.values():
            for selected_id in device_ids:
                device = self.store.get(selected_id)
                if not device:
                    continue
                latest = latest_by_key.get((selected_id, scenario["slug"]))
                active = latest if latest and latest["enabled"] else None
                unavailable_reason = self._activation_reason(scenario, device)
                if unavailable_reason is None and selected_id in active_device_ids:
                    unavailable_reason = "Reset the active scenario for this device first"
                results.append({
                    **scenario,
                    "runtime_capable": scenario.get("runtime_capable", True),
                    "device_id": selected_id,
                    "active": bool(active and runtime_enabled),
                    "stored_active": bool(active),
                    "run_id": latest["run_id"] if latest else None,
                    "verification_status": latest["verification_status"] if latest else "not_run",
                    "activation_available": unavailable_reason is None,
                    "unavailable_reason": unavailable_reason,
                })
        return results

    def _activation_reason(self, scenario, device):
        if not scenario.get("runtime_capable", True):
            return "Requires the Phase 3 Linux network plane"
        if not self.runtime_enabled():
            return "Explicit isolated-lab scenario activation is disabled"
        if device["device_id"] not in scenario.get("affected_devices", []):
            return "Device is not in this scenario's affected-device list"
        if device["profile_id"] not in scenario["affected_profiles"]:
            return "Device profile is not affected by this scenario"
        if device["status"] != "online":
            return "Device must be connected and online"
        if scenario["slug"] in {"default-credentials", "weak-authentication", "information-disclosure", "weak-device-configuration", "insecure-nvr-configuration"} and not any(device["services"].get(service, False) for service in ("http", "https")):
            return "Device management service is disabled"
        if scenario["slug"] == "insecure-http-management" and device["profile_id"] != "secure_ip_camera":
            return "Requires the Secure IP Camera profile"
        if scenario["slug"] == "anonymous-rtsp" and not device["services"].get("rtsp", False):
            return "RTSP service is disabled"
        if scenario["slug"] == "anonymous-rtsp" and os.getenv("MEDIA_AUTH_CALLBACK_ENABLED", "false").lower() != "true":
            return "MediaMTX external-auth callback is not configured"
        return None

    def _scenario(self, scenario_id):
        scenario = self.scenarios.get(scenario_id)
        if not scenario:
            raise KeyError(scenario_id)
        return scenario

    def activate(self, scenario_id: str, device_id: str, configuration=None):
        scenario = self._scenario(scenario_id)
        device = self.store.get(device_id)
        if not device:
            raise KeyError(device_id)
        if not scenario.get("runtime_capable", True):
            raise NotImplementedError("This scenario requires the Phase 3 Linux network plane")
        reason = self._activation_reason(scenario, device)
        if reason:
            if not self.runtime_enabled():
                raise PermissionError(reason)
            raise ValueError(reason)
        configuration = configuration or {}
        if not isinstance(configuration, dict):
            raise ValueError("Scenario configuration must be an object")
        if scenario_id == "exposed-unnecessary-service":
            if set(configuration) != {"service"} or not isinstance(configuration.get("service"), str):
                raise ValueError("Select exactly one supported service to expose")
        elif configuration:
            raise ValueError("This scenario does not accept additional configuration")

        if scenario_id in {"default-credentials", "weak-authentication", "information-disclosure", "weak-device-configuration", "insecure-nvr-configuration"}:
            if not any(device["services"].get(service, False) for service in ("http", "https")):
                raise ValueError("Enable a supported management service before activation")
        if scenario_id == "anonymous-rtsp":
            if os.getenv("MEDIA_AUTH_CALLBACK_ENABLED", "false").lower() != "true":
                raise ValueError("RTSP scenarios require the MediaMTX external-auth callback")
            if device["device_kind"] != "camera" or not device["services"].get("rtsp"):
                raise ValueError("Anonymous RTSP scenario requires a camera with RTSP enabled")
            state = rtsp_statuses([device_id]).get(device_id)
            if state != "online":
                raise ValueError("RTSP publisher must be online before activation")
        if scenario_id == "insecure-http-management" and device["profile_id"] != "secure_ip_camera":
            raise ValueError("This scenario requires a Secure IP Camera profile")
        if scenario_id == "insecure-nvr-configuration" and device_id.upper() != "NVR-01":
            raise ValueError("This scenario applies only to NVR-01")
        if scenario_id == "insecure-nvr-configuration":
            try:
                if nvr_json("/status").get("service") != "ready":
                    raise ValueError("NVR service is not ready")
            except Exception as exc:
                raise ValueError("NVR service must be healthy before scenario activation") from exc
        if scenario_id == "exposed-unnecessary-service":
            service = configuration.get("service")
            definition = self.store.profile_definition(device["profile_id"])
            if service not in {"http", "https", "rtsp", "onvif", "events"}:
                raise ValueError("Choose a supported service to expose")
            if service not in definition["capabilities"]:
                raise ValueError("The device profile does not implement that service")
            if device["services"].get(service, False):
                raise ValueError("The selected service is already enabled")
            if service == "rtsp" and device["device_kind"] != "camera":
                raise ValueError("RTSP exposure requires a camera device")
            if service == "rtsp" and device["services"].get("rtsp", False):
                raise ValueError("The selected RTSP service is already enabled")
            if service == "rtsp" and os.getenv("MEDIA_AUTH_CALLBACK_ENABLED", "false").lower() != "true":
                raise ValueError("RTSP scenarios require the MediaMTX external-auth callback")
        baseline = device["settings"] if scenario_id == "weak-device-configuration" else None
        return self.store.activate_scenario(scenario_id, device_id, self.scope_id, configuration, baseline)

    def deactivate(self, scenario_id: str, device_id: str):
        self._scenario(scenario_id)
        return self.store.deactivate_scenario(scenario_id, device_id)

    @staticmethod
    def _http_probe(url, method="GET", credentials=None, payload=None):
        headers = {}
        data = None
        if credentials:
            encoded = base64.b64encode(f"{credentials['username']}:{credentials['password']}".encode()).decode()
            headers["Authorization"] = f"Basic {encoded}"
        if payload is not None:
            if isinstance(payload, bytes):
                data = payload
                headers["Content-Type"] = "application/soap+xml; charset=utf-8"
            else:
                data = json.dumps(payload).encode()
                headers["Content-Type"] = "application/json"
        request = Request(url, data=data, headers=headers, method=method)
        context = ssl._create_unverified_context() if url.startswith("https://") else None
        try:
            with urlopen(request, context=context, timeout=4) as response:
                body = response.read(256_000)
                return response.status, response.headers, body
        except HTTPError as exc:
            return exc.code, exc.headers, exc.read(64_000)
        except (OSError, URLError) as exc:
            return 0, {}, str(exc).encode()

    def _device_url(self, device, protocol):
        variable = "DEVICE_HTTPS_INTERNAL_URL" if protocol == "https" else "DEVICE_EMULATOR_INTERNAL_URL"
        fallback = os.getenv("DEVICE_HTTPS_PUBLIC_BASE_URL", "https://127.0.0.1:8445") if protocol == "https" else os.getenv("DEVICE_HTTP_PUBLIC_BASE_URL", "http://127.0.0.1:8092")
        return f"{os.getenv(variable, fallback).rstrip('/')}/devices/{device['device_id']}"

    def _management_protocol(self, device):
        return "http" if device["services"].get("http") else "https"

    def _probe_rtsp_frame(self, device, anonymous):
        camera = camera_by_id(device["device_id"])
        if not camera:
            return False, {"protocol": "rtsp", "error": "Device has no camera stream"}
        base = os.getenv("RTSP_INTERNAL_BASE_URL", os.getenv("RTSP_RECORD_BASE_URL", "rtsp://127.0.0.1:8554")).rstrip("/")
        url = f"{base}/{camera['stream']['path']}"
        if not anonymous:
            username = quote(camera_username(camera), safe="")
            password = quote(camera_password(camera), safe="")
            url = url.replace("rtsp://", f"rtsp://{username}:{password}@", 1)
        ffmpeg = os.getenv("FFMPEG_BIN")
        if not ffmpeg:
            try:
                import imageio_ffmpeg

                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            except (ImportError, RuntimeError):
                return False, {"protocol": "rtsp", "error": "FFmpeg probe client is unavailable"}
        try:
            result = subprocess.run(
                [ffmpeg, "-nostdin", "-v", "error", "-rtsp_transport", "tcp", "-timeout", "5000000", "-i", url, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
                capture_output=True,
                timeout=12,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False, {"protocol": "rtsp", "error": "FFmpeg RTSP verification failed or timed out"}
        verified = result.returncode == 0 and result.stdout.startswith(b"\xff\xd8") and result.stdout.endswith(b"\xff\xd9")
        diagnostic = result.stderr.decode(errors="replace")[-300:]
        if not anonymous:
            diagnostic = diagnostic.replace(url, "<RTSP source>")
        return verified, {
            "protocol": "rtsp",
            "device_id": device["device_id"],
            "anonymous": bool(anonymous),
            "ffmpeg_returncode": result.returncode,
            "frame_bytes": len(result.stdout) if verified else 0,
            "frame_sha256": hashlib.sha256(result.stdout).hexdigest() if verified else None,
            "error": None if verified else diagnostic,
        }

    def _verify_http_scenario(self, scenario_id, device, active):
        protocol = self._management_protocol(device)
        base = self._device_url(device, protocol)
        info_url = f"{base}/device/info"
        config_url = f"{base}/device/config"
        if scenario_id == "default-credentials":
            status, _, body = self._http_probe(config_url, credentials=DEFAULT_CREDENTIALS)
            parsed = json.loads(body) if status == 200 else {}
            identity_matches = parsed.get("device_id") == device["device_id"]
            passed = (status == 200 and identity_matches) if active else status == 401
            return passed, {"protocol": protocol, "endpoint": "/device/config", "credential_type": "scenario-default", "status_code": status, "device_id_matches": identity_matches, "response_sha256": hashlib.sha256(body).hexdigest()}
        if scenario_id == "weak-authentication":
            status, _, body = self._http_probe(config_url, credentials=WEAK_CREDENTIALS)
            parsed = json.loads(body) if status == 200 else {}
            identity_matches = parsed.get("device_id") == device["device_id"]
            passed = (status == 200 and identity_matches) if active else status == 401
            return passed, {"protocol": protocol, "endpoint": "/device/config", "credential_type": "weak-alternate", "status_code": status, "device_id_matches": identity_matches, "response_sha256": hashlib.sha256(body).hexdigest()}
        if scenario_id == "insecure-http-management":
            status, headers, body = self._http_probe(self._device_url(device, "http") + "/device/info")
            parsed = json.loads(body) if status == 200 else {}
            identity_matches = parsed.get("device_id") == device["device_id"]
            passed = (status == 200 and identity_matches) if active else status == 503
            return passed, {"protocol": "http", "endpoint": "/device/info", "status_code": status, "device_id_matches": identity_matches, "server_banner": headers.get("Server"), "response_sha256": hashlib.sha256(body).hexdigest()}
        if scenario_id == "information-disclosure":
            status, _, body = self._http_probe(config_url)
            parsed = json.loads(body) if status == 200 else {}
            disclosed = bool(parsed.get("settings", {}).get("firmware"))
            identity_matches = parsed.get("device_id") == device["device_id"]
            passed = (status == 200 and disclosed and identity_matches) if active else status == 401
            return passed, {"protocol": protocol, "endpoint": "/device/config", "status_code": status, "device_id_matches": identity_matches, "firmware_disclosed": disclosed, "response_sha256": hashlib.sha256(body).hexdigest()}
        if scenario_id == "weak-device-configuration":
            marker = f"scenario-verified-{device['device_id'].lower()}"
            status, _, body = self._http_probe(f"{base}/device/config", method="PUT", payload={"hostname": marker})
            if status == 200:
                updated = json.loads(body)
                readback = updated.get("settings", {}).get("hostname")
                identity_matches = updated.get("device_id") == device["device_id"]
            else:
                readback = None
                identity_matches = False
            passed = (status == 200 and readback == marker and identity_matches) if active else status == 401
            return passed, {"protocol": protocol, "endpoint": "/device/config", "status_code": status, "device_id_matches": identity_matches, "readback_matches": readback == marker, "response_sha256": hashlib.sha256(body).hexdigest()}
        if scenario_id == "insecure-nvr-configuration":
            status, _, body = self._http_probe(config_url)
            parsed = json.loads(body) if status == 200 else {}
            nvr_config = parsed.get("nvr", {})
            disclosed = bool(nvr_config.get("recording_quota_bytes") and nvr_config.get("recording_retention_days"))
            identity_matches = parsed.get("device_id") == "NVR-01"
            passed = (status == 200 and disclosed and identity_matches) if active else status == 401
            return passed, {"protocol": protocol, "endpoint": "/device/config", "status_code": status, "device_id_matches": identity_matches, "nvr_configuration_disclosed": disclosed, "response_sha256": hashlib.sha256(body).hexdigest()}
        return False, {"error": "Unsupported HTTP verifier"}

    def _verify_exposed_service(self, device, configuration, active):
        service = configuration.get("service", "")
        if service == "rtsp":
            verified, evidence = self._probe_rtsp_frame(device, anonymous=False)
            return verified if active else not verified, evidence
        if service == "onvif":
            camera_id = device["device_id"]
            camera = camera_by_id(camera_id)
            if not camera:
                return False, {"protocol": "onvif", "error": "Not a camera"}
            from .camera_config import camera_password, camera_username

            credentials = {"username": camera_username(camera), "password": camera_password(camera)}
            body = b'<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:tds="http://www.onvif.org/ver10/device/wsdl"><s:Body><tds:GetDeviceInformation/></s:Body></s:Envelope>'
            status, _, response = self._http_probe(f"{os.getenv('ONVIF_INTERNAL_URL', 'http://127.0.0.1:8081').rstrip('/')}/{camera_id}/onvif/device_service", method="POST", credentials=credentials, payload=body)
            if status == 0:
                return False, {"protocol": "onvif", "status_code": status}
            verified = status == 200 and b"GetDeviceInformationResponse" in response
            return verified if active else not verified, {"protocol": "onvif", "endpoint": "/onvif/device_service", "status_code": status, "response_sha256": hashlib.sha256(response).hexdigest(), "request_sha256": hashlib.sha256(body).hexdigest()}
        protocol = "https" if service == "https" else "http"
        path = "events?after_id=0" if service == "events" else "health"
        status, headers, body = self._http_probe(f"{self._device_url(device, protocol)}/{path}")
        exposed = status not in {0, 404, 503}
        return exposed if active else not exposed, {"protocol": service, "status_code": status, "server_banner": headers.get("Server"), "response_sha256": hashlib.sha256(body).hexdigest()}

    def verify(self, scenario_id: str, device_id: str):
        scenario = self._scenario(scenario_id)
        device = self.store.get(device_id)
        if not device:
            raise KeyError(device_id)
        if not scenario.get("runtime_capable", True):
            return {"status": "blocked", "verified": False, "reason": "Requires the Phase 3 Linux network plane", "evidence": None}
        run = self.store.active_scenario(device_id, scenario_id)
        active = bool(run and self.runtime_enabled())
        previous = run or self.store.latest_scenario_run(device_id, scenario_id)
        if not previous and not active:
            return {"scenario_id": scenario_id, "device_id": device_id.upper(), "scenario_active": False, "verified": False, "status": "baseline", "evidence": None, "findings": self.store.findings(device_id=device_id)}
        if scenario_id == "anonymous-rtsp" or (scenario_id == "exposed-unnecessary-service" and previous and previous["configuration"].get("service") == "rtsp"):
            anonymous = scenario_id == "anonymous-rtsp"
            probe_succeeded, evidence = self._probe_rtsp_frame(device, anonymous)
            passed = probe_succeeded if active else not probe_succeeded
        elif scenario_id == "exposed-unnecessary-service":
            configuration = previous["configuration"] if previous else {}
            passed, evidence = self._verify_exposed_service(device, configuration, active)
        else:
            passed, evidence = self._verify_http_scenario(scenario_id, device, active)
        verification = self.store.record_scenario_verification(scenario_id, device_id, passed, evidence, scenario["severity"])
        return {
            "scenario_id": scenario_id,
            "device_id": device_id.upper(),
            "scenario_active": active,
            "verified": bool(passed and active),
            "status": "verified_vulnerable" if passed and active else "remediated" if passed and not active and previous else "baseline_secure" if passed and not previous else "verification_failed",
            "evidence": evidence,
            "findings": verification,
        }
