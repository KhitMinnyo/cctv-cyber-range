import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "config"))

from camera_manifest import device_management_password, device_management_username  # noqa: E402


def read_master():
    env_file = ROOT / ".env"
    if not env_file.exists():
        raise SystemExit(".env is missing; run scripts/install.sh first")
    for line in env_file.read_text().splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() == "RTSP_CREDENTIAL_MASTER":
            return value.strip()
    raise SystemExit("RTSP_CREDENTIAL_MASTER is missing from .env")


def main():
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {Path(sys.argv[0]).name} CAM-01|NVR-01")
    device_id = sys.argv[1].upper()
    profiles = json.loads((ROOT / "config" / "device_profiles.json").read_text())
    if device_id not in profiles["devices"]:
        raise SystemExit(f"Unknown device: {device_id}")
    os.environ["RTSP_CREDENTIAL_MASTER"] = read_master()
    print(f"Initial management username: {device_management_username(device_id)}")
    print(f"Initial management password: {device_management_password(device_id)}")
    print("These derived credentials are valid only until changed through the local control API.")


if __name__ == "__main__":
    main()
