import copy
import json

import pytest

from app.camera_config import load_cameras
from app.device_store import DeviceBehaviorStore


MASTER = "device-store-test-master-secret-0123456789"


def test_all_synthetic_profiles_are_seeded_as_independent_persistent_devices(tmp_path):
    store = DeviceBehaviorStore(tmp_path / "devices.sqlite3", master=MASTER)
    devices = store.list()
    assert len(devices) == 13
    assert {device["profile_id"] for device in devices} == {
        "generic_ip_camera", "onvif_camera", "legacy_ip_camera", "secure_ip_camera",
        "ptz_camera", "misconfigured_camera", "dvr_nvr",
    }
    assert store.get("CAM-01")["profile_id"] == "generic_ip_camera"
    assert store.get("NVR-01")["device_kind"] == "nvr"

    store.update_settings("CAM-01", {"hostname": "north-gate", "ntp_server": "time.example.test"})
    store.set_services("CAM-01", {"https": False})
    store.set_connected("CAM-01", False)
    reloaded = DeviceBehaviorStore(tmp_path / "devices.sqlite3", master=MASTER)
    first = reloaded.get("CAM-01")
    second = reloaded.get("CAM-02")
    assert first["settings"]["hostname"] == "north-gate"
    assert first["settings"]["ntp_server"] == "time.example.test"
    assert first["services"]["https"] is False
    assert first["status"] == "disconnected"
    assert second["settings"]["hostname"] == "cam-02"
    assert second["services"]["https"] is True
    assert second["status"] == "online"


def test_management_credentials_are_salted_and_export_does_not_disclose_passwords(tmp_path):
    store = DeviceBehaviorStore(tmp_path / "devices.sqlite3", master=MASTER)
    device = store.get("CAM-01")
    assert device["credential_configured"] is True
    assert store.authenticate("CAM-01", device["credential_username"], "wrong-password") is False
    assert store.set_credentials("CAM-01", "operator1", "correct-horse-battery-7")["credential_username"] == "operator1"
    assert store.authenticate("CAM-01", "operator1", "correct-horse-battery-7") is True
    assert store.authenticate("CAM-02", "operator1", "correct-horse-battery-7") is False
    serialized = json.dumps(store.export_config())
    assert "correct-horse-battery-7" not in serialized
    assert "credential_hash" not in serialized
    assert "credential_salt" not in serialized


def test_device_configuration_import_is_validated_before_persisting_any_changes(tmp_path):
    store = DeviceBehaviorStore(tmp_path / "devices.sqlite3", master=MASTER)
    original = store.export_config()
    changed = copy.deepcopy(original)
    changed["devices"][0]["settings"]["hostname"] = "changed-host"
    changed["devices"][-1]["profile_id"] = "legacy_ip_camera"

    with pytest.raises(ValueError, match="DVR/NVR profile"):
        store.import_config(changed)
    assert store.get("CAM-01")["settings"]["hostname"] == "cam-01"

    malformed = copy.deepcopy(original)
    malformed["devices"][0]["device_id"] = []
    with pytest.raises(ValueError, match="exactly once"):
        store.import_config(malformed)

    changed["devices"][-1]["profile_id"] = "dvr_nvr"
    restored = store.import_config(changed)
    assert restored["devices"][0]["settings"]["hostname"] == "changed-host"


def test_only_synthetic_devices_in_profile_manifest_are_editable(tmp_path):
    store = DeviceBehaviorStore(tmp_path / "devices.sqlite3", master=MASTER)
    with pytest.raises(ValueError, match="does not support"):
        store.set_services("CAM-04", {"https": True})
    with pytest.raises(ValueError, match="reserved"):
        store.change_profile("CAM-01", "dvr_nvr")
    with pytest.raises(ValueError, match="timezone-aware"):
        store.sync_time("CAM-01", __import__("datetime").datetime(2026, 1, 1))


def test_profile_manifest_covers_every_camera_and_nvr_once():
    profile_file = DeviceBehaviorStore(master=MASTER).profiles_doc
    expected = {camera["device_id"] for camera in load_cameras()} | {"NVR-01"}
    assert set(profile_file["devices"]) == expected
    assert len(profile_file["devices"]) == len(expected)
