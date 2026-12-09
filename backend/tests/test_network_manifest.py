import copy
import json
from pathlib import Path

import pytest

from app.camera_config import load_cameras
from network_manifest import network_manifest_path, validate_camera_assignments

ROOT = Path(__file__).resolve().parents[2]


def test_network_manifest_matches_requested_camera_segments():
    cameras = load_cameras()
    assert [camera["ip_address"] for camera in cameras[:6]] == [f"10.10.20.{host}" for host in range(101, 107)]
    assert [camera["ip_address"] for camera in cameras[6:]] == [f"10.10.30.{host}" for host in range(107, 113)]
    assert [camera["vlan"] for camera in cameras[:6]] == [10] * 6
    assert [camera["vlan"] for camera in cameras[6:]] == [20] * 6


def test_network_manifest_rejects_camera_outside_assigned_segment():
    cameras = copy.deepcopy(load_cameras())
    cameras[0]["ip_address"] = "10.10.30.101"
    with pytest.raises(ValueError, match="Network assignment mismatch"):
        validate_camera_assignments(cameras)


def test_network_manifest_lists_requested_subnets():
    document = json.loads((ROOT / "config" / "network.json").read_text())
    attacker = next(segment for segment in document["segments"] if segment["id"] == "attacker")
    assert attacker["vlan_id"] == 30
    cidrs = [segment["cidr"] for segment in document["segments"]]
    assert cidrs == [
        "10.10.10.0/24",
        "10.10.20.0/24",
        "10.10.30.0/24",
        "10.10.40.0/24",
        "10.10.50.0/24",
    ]


def test_network_manifest_follows_custom_camera_manifest(monkeypatch, tmp_path):
    camera_manifest = tmp_path / "cameras.json"
    monkeypatch.setenv("CAMERA_MANIFEST", str(camera_manifest))
    monkeypatch.delenv("NETWORK_MANIFEST", raising=False)

    assert network_manifest_path() == tmp_path / "network.json"


def test_network_manifest_rejects_overlapping_segments(monkeypatch, tmp_path):
    document = json.loads((ROOT / "config" / "network.json").read_text())
    document["segments"][1]["cidr"] = "10.10.10.0/24"
    document["segments"][1]["gateway"] = "10.10.10.1"
    path = tmp_path / "network.json"
    path.write_text(json.dumps(document))
    monkeypatch.setenv("NETWORK_MANIFEST", str(path))

    with pytest.raises(ValueError, match="overlaps"):
        validate_camera_assignments(load_cameras())


@pytest.mark.parametrize(("field", "value", "error"), [
    ("ip_address", "10.10.20.0", "Reserved camera IP"),
    ("ip_address", "10.10.20.1", "Reserved camera IP"),
    ("ip_address", "10.10.20.255", "Reserved camera IP"),
    ("ip_address", "10.10.20.101", "Duplicate camera IP"),
    ("mac_address", "02:cc:7a:0a:01:01", "Duplicate camera MAC"),
    ("mac_address", "01:00:00:00:00:01", "Invalid camera MAC"),
    ("mac_address", "00:00:00:00:00:00", "Invalid camera MAC"),
    ("mac_address", "not-a-mac", "Invalid camera MAC"),
])
def test_rejects_unusable_or_duplicate_camera_identity(field, value, error):
    cameras = copy.deepcopy(load_cameras())
    cameras[1][field] = value
    with pytest.raises(ValueError, match=error):
        validate_camera_assignments(cameras)
