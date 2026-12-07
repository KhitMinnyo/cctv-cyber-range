from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .camera_config import load_cameras
from camera_manifest import device_management_password, device_management_username


PROFILE_PATH = Path(os.getenv("CAMERA_CONFIG_DIR", Path(__file__).resolve().parents[2] / "config")) / "device_profiles.json"
PASSWORD_ITERATIONS = 160_000
SERVICES = {"http", "https", "rtsp", "onvif", "events"}
SETTINGS = {"hostname", "name", "manufacturer", "model", "firmware", "location", "timezone", "ntp_server", "daylight_savings"}


def now_utc():
    return datetime.now(timezone.utc)


def iso(value=None):
    return (value or now_utc()).astimezone(timezone.utc).isoformat()


def state_database_path() -> Path:
    configured = os.getenv("DEVICE_STATE_PATH")
    if configured:
        return Path(configured)
    database_url = os.getenv("DATABASE_URL", "sqlite:///./data/cctv-range.db")
    if database_url.startswith("sqlite:///"):
        database = Path(database_url.removeprefix("sqlite:///"))
        return database.with_name(f"{database.stem}-device-state.sqlite3")
    return Path("./data/device-state.sqlite3")


class DeviceBehaviorStore:
    def __init__(self, path: Optional[Path] = None, master: Optional[str] = None, cameras=None, profile_path: Optional[Path] = None):
        self.path = Path(path or state_database_path()).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.master = master if master is not None else os.getenv("RTSP_CREDENTIAL_MASTER", "")
        self.profiles_doc = json.loads(Path(profile_path or PROFILE_PATH).read_text())
        self.profiles = self.profiles_doc["profiles"]
        self.devices = {camera["device_id"]: camera for camera in (cameras or load_cameras())}
        for device_id, profile_id in self.profiles_doc["devices"].items():
            if device_id == "NVR-01":
                self.devices[device_id] = {
                    "device_id": device_id,
                    "name": "Range Recorder",
                    "manufacturer": "CCTV Cyber Range",
                    "model": "Synthetic NVR-12",
                    "firmware": "range-nvr-1.0",
                    "ip_address": None,
                    "mac_address": None,
                    "vlan": None,
                    "location": "Recording segment",
                    "profile": "secure",
                    "ptz": False,
                }
            elif device_id not in self.devices:
                raise ValueError(f"Unknown device in profile map: {device_id}")
            if profile_id not in self.profiles:
                raise ValueError(f"Unknown device profile: {profile_id}")
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS device_behavior (
                    device_id TEXT PRIMARY KEY,
                    device_kind TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    settings_json TEXT NOT NULL,
                    services_json TEXT NOT NULL,
                    connected INTEGER NOT NULL,
                    restart_until TEXT,
                    time_offset_seconds REAL NOT NULL DEFAULT 0,
                    credential_username TEXT NOT NULL,
                    credential_salt BLOB NOT NULL,
                    credential_hash BLOB NOT NULL,
                    credential_configured INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS device_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    details_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_device_events_device_id ON device_events(device_id, id);
                """
            )
            for device_id, device in self.devices.items():
                profile_id = self.profiles_doc["devices"][device_id]
                profile = self.profiles[profile_id]
                salt = secrets.token_bytes(16)
                password = self._initial_password(device_id)
                connection.execute(
                    """INSERT OR IGNORE INTO device_behavior
                    (device_id, device_kind, profile_id, settings_json, services_json, connected,
                     restart_until, time_offset_seconds, credential_username, credential_salt,
                     credential_hash, credential_configured, updated_at)
                    VALUES (?, ?, ?, ?, ?, 1, NULL, 0, ?, ?, ?, ?, ?)""",
                    (
                        device_id,
                        "nvr" if device_id == "NVR-01" else "camera",
                        profile_id,
                        json.dumps(self._initial_settings(device)),
                        json.dumps(profile["services"]),
                        device_management_username(device_id),
                        salt,
                        self._hash(password, salt),
                        int(bool(self.master)),
                        iso(),
                    ),
                )

    def connect(self):
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=30000")
        return connection

    def _initial_password(self, device_id):
        if self.master:
            return device_management_password(device_id, self.master)
        return secrets.token_urlsafe(32)

    @staticmethod
    def _hash(password, salt):
        return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)

    @staticmethod
    def _initial_settings(device):
        return {
            "hostname": device["device_id"].lower(),
            "name": device["name"],
            "manufacturer": device["manufacturer"],
            "model": device["model"],
            "firmware": device["firmware"],
            "location": device["location"],
            "timezone": "UTC",
            "ntp_server": "pool.ntp.org",
            "daylight_savings": False,
            "ip_address": device.get("ip_address"),
            "mac_address": device.get("mac_address"),
            "vlan": device.get("vlan"),
        }

    @staticmethod
    def validate_settings(values: dict):
        if not isinstance(values, dict) or set(values) - SETTINGS:
            raise ValueError("Unsupported device configuration fields")
        for key in ("hostname", "name", "manufacturer", "model", "firmware", "location", "timezone", "ntp_server"):
            if key in values and (not isinstance(values[key], str) or not values[key] or len(values[key]) > 120):
                raise ValueError(f"{key} must be a non-empty string of at most 120 characters")
            if key in values and any(ord(char) < 32 or ord(char) == 127 for char in values[key]):
                raise ValueError(f"{key} cannot contain control characters")
        if "hostname" in values and not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", values["hostname"]):
            raise ValueError("Hostname is invalid")
        if "timezone" in values:
            try:
                ZoneInfo(values["timezone"])
            except ZoneInfoNotFoundError as exc:
                raise ValueError("Unknown timezone") from exc
        if "ntp_server" in values and not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", values["ntp_server"]):
            raise ValueError("NTP server must be a hostname or address")
        if "daylight_savings" in values and not isinstance(values["daylight_savings"], bool):
            raise ValueError("daylight_savings must be boolean")

    def profile_definition(self, profile_id):
        return self.profiles[profile_id]

    def get(self, device_id: str):
        normalized = device_id.upper()
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM device_behavior WHERE device_id = ?", (normalized,)).fetchone()
            if not row:
                return None
            if row["restart_until"] and row["restart_until"] <= iso():
                connection.execute("UPDATE device_behavior SET restart_until = NULL, updated_at = ? WHERE device_id = ?", (iso(), normalized))
                self._event(connection, normalized, "restart_completed", {})
                row = connection.execute("SELECT * FROM device_behavior WHERE device_id = ?", (normalized,)).fetchone()
        return self._public(row)

    def list(self):
        with self.connect() as connection:
            ids = [row["device_id"] for row in connection.execute("SELECT device_id FROM device_behavior ORDER BY device_kind, device_id")]
        return [self.get(device_id) for device_id in ids]

    def _public(self, row):
        result = {
            "device_id": row["device_id"],
            "device_kind": row["device_kind"],
            "profile_id": row["profile_id"],
            "profile_label": self.profiles[row["profile_id"]]["label"],
            "settings": json.loads(row["settings_json"]),
            "services": json.loads(row["services_json"]),
            "connected": bool(row["connected"]),
            "status": "disconnected" if not row["connected"] else "restarting" if row["restart_until"] and row["restart_until"] > iso() else "online",
            "restart_until": row["restart_until"],
            "device_time": iso(now_utc() + timedelta(seconds=row["time_offset_seconds"])),
            "credential_username": row["credential_username"],
            "credential_configured": bool(row["credential_configured"]),
            "updated_at": row["updated_at"],
            "capabilities": self.profiles[row["profile_id"]]["capabilities"],
        }
        result["http_url"] = f"{os.getenv('DEVICE_HTTP_PUBLIC_BASE_URL', 'http://127.0.0.1:8092').rstrip('/')}/devices/{result['device_id']}"
        result["https_url"] = f"{os.getenv('DEVICE_HTTPS_PUBLIC_BASE_URL', 'https://127.0.0.1:8445').rstrip('/')}/devices/{result['device_id']}"
        return result

    def is_available(self, device_id: str, service: str) -> bool:
        device = self.get(device_id)
        return bool(device and device["status"] == "online" and device["services"].get(service, False))

    def authenticate(self, device_id: str, username: str, password: str) -> bool:
        with self.connect() as connection:
            row = connection.execute("SELECT credential_username, credential_salt, credential_hash FROM device_behavior WHERE device_id = ?", (device_id.upper(),)).fetchone()
        if not row or not hmac.compare_digest(row["credential_username"], username):
            return False
        supplied = self._hash(password, row["credential_salt"])
        return hmac.compare_digest(supplied, row["credential_hash"])

    def _event(self, connection, device_id, event_type, details):
        connection.execute(
            "INSERT INTO device_events(device_id, occurred_at, event_type, details_json) VALUES (?, ?, ?, ?)",
            (device_id, iso(), event_type, json.dumps(details, sort_keys=True)),
        )
        connection.execute(
            "DELETE FROM device_events WHERE device_id = ? AND id NOT IN (SELECT id FROM device_events WHERE device_id = ? ORDER BY id DESC LIMIT 500)",
            (device_id, device_id),
        )

    def add_event(self, device_id: str, event_type: str, details=None):
        if device_id.upper() not in self.devices:
            raise KeyError(device_id)
        with self.connect() as connection:
            self._event(connection, device_id.upper(), event_type, details or {})

    def events(self, device_id: str, after_id=0, limit=100):
        if device_id.upper() not in self.devices:
            return None
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM device_events WHERE device_id = ? AND id > ? ORDER BY id LIMIT ?",
                (device_id.upper(), max(0, after_id), min(max(1, limit), 500)),
            ).fetchall()
        return [{"id": row["id"], "device_id": row["device_id"], "occurred_at": row["occurred_at"], "event_type": row["event_type"], "details": json.loads(row["details_json"])} for row in rows]

    def update_settings(self, device_id: str, values: dict):
        normalized = device_id.upper()
        if normalized not in self.devices or not values:
            raise ValueError("Unsupported device configuration fields")
        self.validate_settings(values)
        with self.connect() as connection:
            row = connection.execute("SELECT settings_json FROM device_behavior WHERE device_id = ?", (normalized,)).fetchone()
            if not row:
                raise KeyError(device_id)
            settings = json.loads(row["settings_json"])
            settings.update(values)
            connection.execute("UPDATE device_behavior SET settings_json = ?, updated_at = ? WHERE device_id = ?", (json.dumps(settings), iso(), normalized))
            self._event(connection, normalized, "configuration_changed", {"fields": sorted(values)})
        return self.get(normalized)

    def set_services(self, device_id: str, services: dict):
        normalized = device_id.upper()
        if normalized not in self.devices or not services or set(services) - SERVICES or any(not isinstance(value, bool) for value in services.values()):
            raise ValueError("Invalid service configuration")
        row = self.get(normalized)
        self.validate_services(row["profile_id"], services)
        with self.connect() as connection:
            row = connection.execute("SELECT profile_id, services_json FROM device_behavior WHERE device_id = ?", (normalized,)).fetchone()
            if not row:
                raise KeyError(device_id)
            current = json.loads(row["services_json"])
            current.update(services)
            connection.execute("UPDATE device_behavior SET services_json = ?, updated_at = ? WHERE device_id = ?", (json.dumps(current), iso(), normalized))
            for service, enabled in services.items():
                self._event(connection, normalized, "service_enabled" if enabled else "service_disabled", {"service": service})
        return self.get(normalized)

    def validate_services(self, profile_id: str, services: dict):
        if profile_id not in self.profiles or not isinstance(services, dict) or not services or set(services) - SERVICES:
            raise ValueError("Invalid service configuration")
        if any(not isinstance(enabled, bool) for enabled in services.values()):
            raise ValueError("Service states must be boolean")
        if any(enabled and service not in self.profiles[profile_id]["capabilities"] for service, enabled in services.items()):
            raise ValueError("Profile does not support one or more requested services")

    def set_connected(self, device_id: str, connected: bool):
        normalized = device_id.upper()
        if normalized not in self.devices:
            raise KeyError(device_id)
        with self.connect() as connection:
            connection.execute("UPDATE device_behavior SET connected = ?, restart_until = NULL, updated_at = ? WHERE device_id = ?", (int(connected), iso(), normalized))
            self._event(connection, normalized, "network_connected" if connected else "network_disconnected", {})
        return self.get(normalized)

    def restart(self, device_id: str, duration_seconds=2):
        normalized = device_id.upper()
        if normalized not in self.devices:
            raise KeyError(device_id)
        if not isinstance(duration_seconds, int) or isinstance(duration_seconds, bool):
            raise ValueError("Restart duration must be an integer")
        until = iso(now_utc() + timedelta(seconds=min(max(1, duration_seconds), 15)))
        with self.connect() as connection:
            connection.execute("UPDATE device_behavior SET restart_until = ?, updated_at = ? WHERE device_id = ?", (until, iso(), normalized))
            self._event(connection, normalized, "restart_started", {"restart_until": until})
        return self.get(normalized)

    def sync_time(self, device_id: str, value: datetime):
        normalized = device_id.upper()
        if normalized not in self.devices:
            raise KeyError(device_id)
        if value.tzinfo is None:
            raise ValueError("Time synchronization requires a timezone-aware timestamp")
        offset = (value.astimezone(timezone.utc) - now_utc()).total_seconds()
        if abs(offset) > 365 * 24 * 60 * 60:
            raise ValueError("Time synchronization offset must be within one year")
        with self.connect() as connection:
            connection.execute("UPDATE device_behavior SET time_offset_seconds = ?, updated_at = ? WHERE device_id = ?", (offset, iso(), normalized))
            self._event(connection, normalized, "time_synchronized", {"offset_seconds": round(offset, 3)})
        return self.get(normalized)

    def set_credentials(self, device_id: str, username: str, password: str):
        normalized = device_id.upper()
        if normalized not in self.devices:
            raise KeyError(device_id)
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,64}", username) or not 12 <= len(password) <= 256:
            raise ValueError("Username or password does not meet device credential requirements")
        salt = secrets.token_bytes(16)
        digest = self._hash(password, salt)
        with self.connect() as connection:
            connection.execute(
                "UPDATE device_behavior SET credential_username = ?, credential_salt = ?, credential_hash = ?, credential_configured = 1, updated_at = ? WHERE device_id = ?",
                (username, salt, digest, iso(), normalized),
            )
            self._event(connection, normalized, "credentials_changed", {"username": username})
        return self.get(normalized)

    def change_profile(self, device_id: str, profile_id: str):
        normalized = device_id.upper()
        if normalized not in self.devices:
            raise KeyError(device_id)
        if profile_id not in self.profiles:
            raise ValueError("Unknown device profile")
        if (normalized == "NVR-01") != (profile_id == "dvr_nvr"):
            raise ValueError("DVR/NVR profile is reserved for the recorder device")
        profile = self.profiles[profile_id]
        with self.connect() as connection:
            connection.execute(
                "UPDATE device_behavior SET profile_id = ?, services_json = ?, updated_at = ? WHERE device_id = ?",
                (profile_id, json.dumps(profile["services"]), iso(), normalized),
            )
            self._event(connection, normalized, "profile_changed", {"profile_id": profile_id})
        return self.get(normalized)

    def export_config(self):
        devices = []
        for device in self.list():
            devices.append({
                "device_id": device["device_id"],
                "profile_id": device["profile_id"],
                "settings": {key: device["settings"][key] for key in SETTINGS if key in device["settings"]},
                "services": device["services"],
                "connected": device["connected"],
            })
        return {"schema_version": 1, "devices": devices}

    def import_config(self, document):
        if not isinstance(document, dict) or type(document.get("schema_version")) is not int or document.get("schema_version") != 1 or not isinstance(document.get("devices"), list):
            raise ValueError("Unsupported device configuration document")
        entries = document["devices"]
        ids = [entry.get("device_id") for entry in entries if isinstance(entry, dict)]
        if len(ids) != len(entries) or any(not isinstance(device_id, str) for device_id in ids) or len(set(ids)) != len(ids) or set(ids) != set(self.devices):
            raise ValueError("Import must contain each configured device exactly once")
        prepared = []
        for entry in entries:
            profile_id = entry.get("profile_id")
            if not isinstance(profile_id, str) or profile_id not in self.profiles:
                raise ValueError(f"Unknown profile for {entry['device_id']}")
            if (entry["device_id"] == "NVR-01") != (profile_id == "dvr_nvr"):
                raise ValueError("DVR/NVR profile is reserved for NVR-01")
            if not isinstance(entry.get("connected"), bool) or not isinstance(entry.get("settings"), dict) or not isinstance(entry.get("services"), dict):
                raise ValueError(f"Malformed import entry for {entry['device_id']}")
            self.validate_settings(entry["settings"])
            if set(entry["services"]) - SERVICES or any(not isinstance(enabled, bool) for enabled in entry["services"].values()):
                raise ValueError(f"Invalid service configuration in import for {entry['device_id']}")
            if any(enabled and service not in self.profiles[profile_id]["capabilities"] for service, enabled in entry["services"].items()):
                raise ValueError(f"Unsupported services in import for {entry['device_id']}")
            with self.connect() as connection:
                current_row = connection.execute("SELECT settings_json FROM device_behavior WHERE device_id = ?", (entry["device_id"],)).fetchone()
            settings = json.loads(current_row["settings_json"])
            settings.update(entry["settings"])
            prepared.append({**entry, "settings": settings})

        with self.connect() as connection:
            for entry in prepared:
                connection.execute(
                    """UPDATE device_behavior SET profile_id = ?, settings_json = ?, services_json = ?,
                    connected = ?, restart_until = NULL, updated_at = ? WHERE device_id = ?""",
                    (entry["profile_id"], json.dumps(entry["settings"]), json.dumps(entry["services"]), int(entry["connected"]), iso(), entry["device_id"]),
                )
                self._event(connection, entry["device_id"], "configuration_imported", {"profile_id": entry["profile_id"]})
        return self.export_config()
