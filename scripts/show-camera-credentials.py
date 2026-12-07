import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "config"))

from camera_manifest import camera_password, camera_username, load_cameras  # noqa: E402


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
        raise SystemExit(f"Usage: {Path(sys.argv[0]).name} CAM-01")
    camera_id = sys.argv[1].upper()
    camera = next((entry for entry in load_cameras() if entry["device_id"] == camera_id), None)
    if camera is None:
        raise SystemExit(f"Unknown camera: {camera_id}")
    os.environ["RTSP_CREDENTIAL_MASTER"] = read_master()
    username = camera_username(camera)
    password = camera_password(camera)
    rtsp_base = os.getenv("RTSP_PUBLIC_BASE_URL", "rtsp://localhost:8554").rstrip("/")
    print(f"RTSP URL: rtsp://{rtsp_base.removeprefix('rtsp://')}/{camera['stream']['path']}")
    print(f"Username: {username}")
    print(f"Password: {password}")


if __name__ == "__main__":
    main()
