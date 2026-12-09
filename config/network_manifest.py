import ipaddress
import json
import os
import re
from pathlib import Path


def network_manifest_path() -> Path:
    configured = os.getenv("NETWORK_MANIFEST")
    if configured:
        return Path(configured)
    camera_manifest = os.getenv("CAMERA_MANIFEST")
    if camera_manifest:
        return Path(camera_manifest).with_name("network.json")
    return Path(__file__).with_name("network.json")


def validate_camera_assignments(cameras):
    document = json.loads(network_manifest_path().read_text())
    segments = document.get("segments", [])
    segment_ids = [segment.get("id") for segment in segments]
    if not segments or len(set(segment_ids)) != len(segment_ids):
        raise ValueError("Network segment IDs must be present and unique")

    networks = {}
    vlans = set()
    memberships = {}
    for segment in segments:
        network = ipaddress.ip_network(segment["cidr"], strict=True)
        gateway = ipaddress.ip_address(segment["gateway"])
        if network.version != 4 or gateway not in network or gateway in {network.network_address, network.broadcast_address}:
            raise ValueError(f"Invalid IPv4 network or gateway for {segment['id']}")
        if any(network.overlaps(existing) for existing in networks.values()):
            raise ValueError(f"Network segment {segment['id']} overlaps another segment")
        networks[segment["id"]] = network

        vlan_id = segment.get("vlan_id")
        if vlan_id is not None:
            if not isinstance(vlan_id, int) or not 1 <= vlan_id <= 4094 or vlan_id in vlans:
                raise ValueError(f"Invalid or duplicate VLAN ID for {segment['id']}")
            vlans.add(vlan_id)
        for camera_id in segment.get("camera_ids", []):
            if camera_id in memberships:
                raise ValueError(f"Camera {camera_id} belongs to multiple network segments")
            memberships[camera_id] = segment

    camera_ids = {camera["device_id"] for camera in cameras}
    if len(camera_ids) != len(cameras) or set(memberships) != camera_ids:
        raise ValueError("Network manifest camera membership must match the camera inventory")
    seen_addresses = set()
    seen_macs = set()
    for camera in cameras:
        segment = memberships[camera["device_id"]]
        address = ipaddress.ip_address(camera["ip_address"])
        if address not in networks[segment["id"]] or camera["vlan"] != segment.get("vlan_id"):
            raise ValueError(f"Network assignment mismatch for {camera['device_id']}")
        network = networks[segment["id"]]
        if address in {network.network_address, network.broadcast_address, ipaddress.ip_address(segment["gateway"])}:
            raise ValueError(f"Reserved camera IP for {camera['device_id']}")
        if address in seen_addresses:
            raise ValueError(f"Duplicate camera IP for {camera['device_id']}")
        mac = camera["mac_address"]
        if not isinstance(mac, str) or not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", mac):
            raise ValueError(f"Invalid camera MAC for {camera['device_id']}")
        mac = mac.lower()
        if int(mac[:2], 16) & 1 or mac == "00:00:00:00:00:00":
            raise ValueError(f"Invalid camera MAC for {camera['device_id']}")
        if mac in seen_macs:
            raise ValueError(f"Duplicate camera MAC for {camera['device_id']}")
        seen_addresses.add(address)
        seen_macs.add(mac)
