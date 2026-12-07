from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
from typing import Optional
from uuid import uuid4


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def timestamp(value: Optional[datetime] = None) -> str:
    return (value or utcnow()).astimezone(timezone.utc).isoformat()


class NvrStore:
    def __init__(self, root: Optional[Path] = None, database: Optional[Path] = None):
        self.root = Path(root or os.getenv("NVR_STORAGE_PATH", "/recordings")).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.database = Path(database or os.getenv("NVR_DATABASE_PATH", self.root / "index.sqlite3"))
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS recording_policies (
                    camera_id TEXT PRIMARY KEY,
                    mode TEXT NOT NULL,
                    schedule_start TEXT NOT NULL,
                    schedule_end TEXT NOT NULL,
                    schedule_days TEXT NOT NULL,
                    schedule_timezone TEXT NOT NULL,
                    motion_threshold REAL NOT NULL,
                    motion_clip_seconds INTEGER NOT NULL,
                    retention_days INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS recordings (
                    id TEXT PRIMARY KEY,
                    camera_id TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    file_location TEXT NOT NULL UNIQUE,
                    file_size_bytes INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    source TEXT NOT NULL,
                    retention_until TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_recordings_camera_started
                    ON recordings(camera_id, started_at);
                CREATE INDEX IF NOT EXISTS ix_recordings_retention
                    ON recordings(status, retention_until);
                """
            )

    def connect(self):
        connection = sqlite3.connect(self.database, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def initialize_policies(self, cameras):
        with self.connect() as connection:
            for camera in cameras:
                mode = "continuous" if camera.get("recording") else "off"
                connection.execute(
                    """INSERT OR IGNORE INTO recording_policies
                    (camera_id, mode, schedule_start, schedule_end, schedule_days,
                     schedule_timezone, motion_threshold, motion_clip_seconds,
                     retention_days, updated_at)
                    VALUES (?, ?, '00:00', '23:59', ?, 'UTC', 12, 30, ?, ?)""",
                    (camera["device_id"], mode, json.dumps(list(range(7))), int(os.getenv("NVR_RETENTION_DAYS", "14")), timestamp()),
                )

    def list_policies(self):
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM recording_policies ORDER BY camera_id").fetchall()
        return [self._policy(row) for row in rows]

    def get_policy(self, camera_id: str):
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM recording_policies WHERE camera_id = ?", (camera_id,)).fetchone()
        return self._policy(row) if row else None

    @staticmethod
    def _policy(row):
        result = dict(row)
        result["schedule_days"] = json.loads(result["schedule_days"])
        return result

    def save_policy(self, camera_id: str, policy: dict):
        values = dict(policy)
        values["schedule_days"] = json.dumps(values["schedule_days"])
        values["updated_at"] = timestamp()
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO recording_policies
                (camera_id, mode, schedule_start, schedule_end, schedule_days,
                 schedule_timezone, motion_threshold, motion_clip_seconds,
                 retention_days, updated_at)
                VALUES (:camera_id, :mode, :schedule_start, :schedule_end, :schedule_days,
                        :schedule_timezone, :motion_threshold, :motion_clip_seconds,
                        :retention_days, :updated_at)
                ON CONFLICT(camera_id) DO UPDATE SET
                    mode=excluded.mode, schedule_start=excluded.schedule_start,
                    schedule_end=excluded.schedule_end, schedule_days=excluded.schedule_days,
                    schedule_timezone=excluded.schedule_timezone,
                    motion_threshold=excluded.motion_threshold,
                    motion_clip_seconds=excluded.motion_clip_seconds,
                    retention_days=excluded.retention_days, updated_at=excluded.updated_at""",
                {"camera_id": camera_id, **values},
            )
        return self.get_policy(camera_id)

    def create_recording(self, camera_id: str, relative_path: str, source: str, retention_days: int):
        recording_id = uuid4().hex
        started_at = utcnow()
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO recordings
                (id, camera_id, started_at, file_location, status, source, retention_until)
                VALUES (?, ?, ?, ?, 'recording', ?, ?)""",
                (recording_id, camera_id, timestamp(started_at), relative_path, source,
                 timestamp(started_at + timedelta(days=retention_days))),
            )
        return self.get_recording(recording_id)

    def finish_recording(self, recording_id: str, status: str, size: int, ended_at: Optional[datetime] = None):
        with self.connect() as connection:
            connection.execute(
                "UPDATE recordings SET ended_at = ?, file_size_bytes = ?, status = ? WHERE id = ?",
                (timestamp(ended_at), size, status, recording_id),
            )
        return self.get_recording(recording_id)

    def get_recording(self, recording_id: str):
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM recordings WHERE id = ?", (recording_id,)).fetchone()
        return dict(row) if row else None

    def list_recordings(self, camera_id=None, start=None, end=None, limit=500):
        conditions = []
        parameters = []
        if camera_id:
            conditions.append("camera_id = ?")
            parameters.append(camera_id)
        if start:
            conditions.append("started_at >= ?")
            parameters.append(start)
        if end:
            conditions.append("started_at <= ?")
            parameters.append(end)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self.connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM recordings {where} ORDER BY started_at DESC LIMIT ?",
                (*parameters, min(max(limit, 1), 1000)),
            ).fetchall()
        return [dict(row) for row in rows]

    def recording_counts(self):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total, SUM(CASE WHEN status = 'recording' THEN 1 ELSE 0 END) AS active FROM recordings"
            ).fetchone()
        return {"total": row["total"], "active": row["active"] or 0}

    def recover_interrupted(self):
        recovered = 0
        now = utcnow()
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM recordings WHERE status = 'recording'").fetchall()
            for row in rows:
                final_path = self.root / row["file_location"]
                partial_path = Path(f"{final_path}.part")
                if final_path.is_file() and final_path.stat().st_size > 0:
                    connection.execute(
                        "UPDATE recordings SET ended_at = ?, file_size_bytes = ?, status = 'completed' WHERE id = ?",
                        (timestamp(datetime.fromtimestamp(final_path.stat().st_mtime, timezone.utc)), final_path.stat().st_size, row["id"]),
                    )
                else:
                    partial_path.unlink(missing_ok=True)
                    connection.execute(
                        "UPDATE recordings SET ended_at = ?, file_size_bytes = 0, status = 'interrupted' WHERE id = ?",
                        (timestamp(now), row["id"]),
                    )
                recovered += 1
        return recovered

    def used_bytes(self, include_partial=True):
        with self.connect() as connection:
            total = connection.execute(
                "SELECT COALESCE(SUM(file_size_bytes), 0) AS bytes FROM recordings WHERE status = 'completed'"
            ).fetchone()["bytes"]
            active = connection.execute("SELECT file_location FROM recordings WHERE status = 'recording'").fetchall()
        if include_partial:
            for row in active:
                partial = Path(f"{self.root / row['file_location']}.part")
                if partial.is_file():
                    total += partial.stat().st_size
        snapshots = self.root / "snapshots"
        if snapshots.exists():
            total += sum(path.stat().st_size for path in snapshots.glob("*.jpg") if path.is_file())
        return total

    def storage_health(self, max_bytes: int):
        usage = shutil.disk_usage(self.root)
        used = self.used_bytes()
        quota_bytes = max(0, max_bytes)
        percent = (used / quota_bytes * 100) if quota_bytes else 100.0
        status = "quota_reached" if used >= quota_bytes or quota_bytes - used <= 256 * 1024 else "low_disk_space" if usage.free < max(used * 2, 1024**3) else "healthy"
        return {
            "used_bytes": used,
            "quota_bytes": quota_bytes,
            "quota_percent": round(min(percent, 100.0), 1),
            "filesystem_free_bytes": usage.free,
            "filesystem_total_bytes": usage.total,
            "health": status,
        }

    def purge_expired(self, now: Optional[datetime] = None):
        cutoff = timestamp(now)
        removed = 0
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT id, file_location FROM recordings WHERE status = 'completed' AND retention_until <= ?",
                (cutoff,),
            ).fetchall()
            for row in rows:
                (self.root / row["file_location"]).unlink(missing_ok=True)
                connection.execute("DELETE FROM recordings WHERE id = ?", (row["id"],))
                removed += 1
        return removed
