"""Deterministic synthetic CCTV scene presets for the lab publisher."""

SCENE_PRESETS = {
    "cctv_hallway": ("0x777c75", "0x454744", "0xb4b9ae", "HALLWAY"),
    "cctv_lobby": ("0x9b968b", "0x565248", "0xc7b98f", "LOBBY"),
    "cctv_parking": ("0x555d60", "0x34383a", "0xc7b85a", "PARKING"),
    "cctv_warehouse": ("0x746d5c", "0x49473f", "0xa99a70", "WAREHOUSE"),
    "cctv_server_room": ("0x48565a", "0x303b3d", "0x47b8aa", "SERVER ROOM"),
    "cctv_reception": ("0x969087", "0x54504a", "0x7297a4", "RECEPTION"),
    "cctv_loading_bay": ("0x77776d", "0x464643", "0xc68d52", "LOADING BAY"),
    "cctv_perimeter": ("0x626c5f", "0x374239", "0xb5ad76", "PERIMETER"),
    "cctv_office": ("0x848078", "0x4e4d49", "0x7994aa", "OFFICE"),
    "cctv_stairwell": ("0x696863", "0x3b3b39", "0xa69a7c", "STAIRWELL"),
    "cctv_corridor": ("0x7e8079", "0x454744", "0xb4b9ae", "CORRIDOR"),
    "cctv_retail": ("0x928b7b", "0x514d45", "0xc28165", "RETAIL"),
}


def scene_for_camera(camera: dict) -> dict:
    """Resolve a named preset, or assign an unknown pattern by stable camera ID."""
    names = tuple(SCENE_PRESETS)
    pattern = camera.get("stream", {}).get("pattern", "")
    name = pattern if pattern in SCENE_PRESETS else names[(int(camera["device_id"][-2:]) - 1) % len(names)]
    wall, floor, accent, label = SCENE_PRESETS[name]
    return {"name": name, "wall": wall, "floor": floor, "accent": accent, "label": label}
