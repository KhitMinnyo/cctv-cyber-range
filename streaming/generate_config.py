import os
import sys
from pathlib import Path

import yaml


CONFIG_DIR = Path(os.getenv("CAMERA_CONFIG_DIR", Path(__file__).resolve().parents[1] / "config"))
OUTPUT_PATH = Path(os.getenv("MEDIAMTX_CONFIG_OUTPUT", "/generated/mediamtx.yml"))
TEMPLATE_PATH = Path(__file__).with_name("mediamtx.yml")
CAMERA_MANIFEST = CONFIG_DIR / "camera_manifest.py"


def load_manifest():
    import sys

    sys.path.insert(0, str(CONFIG_DIR))
    from camera_manifest import camera_password, camera_username, control_api_password, load_cameras

    return camera_password, camera_username, control_api_password, load_cameras


def build_config(master: str, enable_vulnerable: bool = False):
    camera_password, camera_username, control_api_password, load_cameras = load_manifest()
    config = yaml.safe_load(TEMPLATE_PATH.read_text())
    users = []
    paths = {}
    anonymous_paths = []

    for camera in load_cameras():
        path = camera["stream"]["path"]
        users.append({
            "user": camera_username(camera, "publisher"),
            "pass": camera_password(camera, "publisher", master),
            "ips": [],
            "permissions": [{"action": "publish", "path": path}],
        })
        users.append({
            "user": camera_username(camera),
            "pass": camera_password(camera, "viewer", master),
            "ips": [],
            "permissions": [
                {"action": "read", "path": path},
                {"action": "read", "path": camera["stream"]["compat_path"]},
            ],
        })
        if enable_vulnerable and camera["profile"] == "vulnerable":
            anonymous_paths.extend((path, camera["stream"]["compat_path"]))
        paths[path] = {"source": "publisher"}
        paths[camera["stream"]["compat_path"]] = {"source": "redirect", "sourceRedirect": f"/{path}"}

    if anonymous_paths:
        users.append({
            "user": "any",
            "pass": "",
            "ips": [],
            "permissions": [{"action": "read", "path": f"~^({'|'.join(anonymous_paths)})$"}],
        })

    users.append({
        "user": "range-control",
        "pass": control_api_password(master),
        "ips": [],
        "permissions": [{"action": "api"}],
    })
    config["authInternalUsers"] = users
    config["paths"] = paths
    return config


def main():
    master = os.getenv("RTSP_CREDENTIAL_MASTER", "")
    if len(master) < 32:
        raise SystemExit("RTSP_CREDENTIAL_MASTER must contain at least 32 characters")
    enable_vulnerable = os.getenv("ENABLE_VULNERABLE_RTSP", "false").lower() == "true"
    config = build_config(master, enable_vulnerable)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = OUTPUT_PATH.with_suffix(OUTPUT_PATH.suffix + ".tmp")
    temporary_path.write_text(yaml.safe_dump(config, sort_keys=False))
    os.replace(temporary_path, OUTPUT_PATH)


if __name__ == "__main__":
    main()
