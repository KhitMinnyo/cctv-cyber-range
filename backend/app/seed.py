from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Device


def default_cameras():
    cameras = []
    for number in range(1, 13):
        vlan = 10 if number <= 8 else 20
        subnet = "192.168.10" if vlan == 10 else "192.168.20"
        locations = ["North entrance", "Loading bay", "Main lobby", "East corridor", "Parking level 1", "Server room", "South entrance", "Reception", "Warehouse aisle A", "Warehouse aisle B", "Perimeter west", "Perimeter east"]
        cameras.append({
            "device_id": f"CAM-{number:02d}",
            "name": f"Camera {number:02d}",
            "manufacturer": "Northstar Imaging",
            "model": "NS-IPC-4M",
            "firmware": "4.2.1-lab",
            "ip_address": f"{subnet}.{100 + number}",
            "mac_address": f"02:CC:7A:{vlan:02X}:{number:02X}:01",
            "vlan": vlan,
            "location": locations[number - 1],
            "profile": "secure" if number in (3, 8, 11) else "vulnerable",
            "status": "online",
            "recording": number not in (4, 10),
            "motion": number in (2, 6, 9),
        })
    return cameras


def seed_devices(db: Session):
    existing = set(db.scalars(select(Device.device_id)).all())
    for camera in default_cameras():
        if camera["device_id"] not in existing:
            db.add(Device(**camera))
    db.commit()
