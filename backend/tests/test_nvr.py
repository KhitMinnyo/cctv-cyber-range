from datetime import datetime, timedelta, timezone

import pytest

from app.camera_config import load_cameras
from app.nvr_engine import motion_detected, schedule_seconds_remaining
from app.nvr_models import RecordingPolicyInput
from app.nvr_store import NvrStore


def test_policy_defaults_and_validation():
    policy = RecordingPolicyInput(mode="scheduled", schedule_days=[0, 2, 4], schedule_timezone="UTC")
    assert policy.schedule_days == [0, 2, 4]
    with pytest.raises(ValueError, match="HH:MM"):
        RecordingPolicyInput(mode="scheduled", schedule_start="25:00")
    with pytest.raises(ValueError, match="weekdays"):
        RecordingPolicyInput(mode="scheduled", schedule_days=[0, 0])


def test_schedule_window_handles_local_weekday_and_cross_midnight():
    monday = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)
    active = {"schedule_timezone": "UTC", "schedule_start": "09:00", "schedule_end": "11:00", "schedule_days": [0]}
    assert schedule_seconds_remaining(active, monday) == 3600
    assert schedule_seconds_remaining(active, monday.replace(hour=12)) is None

    overnight = {"schedule_timezone": "UTC", "schedule_start": "22:00", "schedule_end": "02:00", "schedule_days": [6]}
    assert schedule_seconds_remaining(overnight, monday.replace(hour=1)) == 3600


def test_motion_detector_uses_decoded_frame_changes():
    previous = bytes(96 * 54)
    changed = bytearray(previous)
    changed[: 96 * 54 // 4] = bytes([100]) * (96 * 54 // 4)
    assert not motion_detected(b"", previous, 10)
    assert motion_detected(previous, bytes(changed), 10)
    assert not motion_detected(previous, previous, 10)


def test_store_persists_policies_sessions_and_recovers_partial_files(tmp_path):
    store = NvrStore(tmp_path / "media")
    camera = load_cameras()[0]
    store.initialize_policies([camera])
    policy = store.get_policy(camera["device_id"])
    assert policy["mode"] == "continuous"

    saved = store.save_policy(camera["device_id"], RecordingPolicyInput(mode="off").model_dump())
    assert saved["mode"] == "off"
    assert NvrStore(tmp_path / "media").get_policy(camera["device_id"])["mode"] == "off"

    completed_path = tmp_path / "media" / "CAM-01" / "recovered.mp4"
    completed_path.parent.mkdir(parents=True)
    completed_path.write_bytes(b"finalized-media")
    complete = store.create_recording("CAM-01", "CAM-01/recovered.mp4", "continuous", 14)
    partial = store.create_recording("CAM-01", "CAM-01/partial.mp4", "continuous", 14)
    partial_path = tmp_path / "media" / "CAM-01" / "partial.mp4.part"
    partial_path.write_bytes(b"unfinished")

    assert store.recover_interrupted() == 2
    assert store.get_recording(complete["id"])["status"] == "completed"
    assert store.get_recording(partial["id"])["status"] == "interrupted"
    assert not partial_path.exists()


def test_storage_quota_counts_in_progress_files_and_retention_deletes_expired_media(tmp_path):
    store = NvrStore(tmp_path / "media")
    partial = store.root / "CAM-01" / "live.mp4.part"
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b"12345")
    store.create_recording("CAM-01", "CAM-01/live.mp4", "continuous", 14)
    assert store.used_bytes() == 5
    assert store.storage_health(5)["health"] == "quota_reached"

    path = store.root / "CAM-01" / "old.mp4"
    path.write_bytes(b"old")
    row = store.create_recording("CAM-01", "CAM-01/old.mp4", "continuous", 1)
    store.finish_recording(row["id"], "completed", path.stat().st_size)
    assert store.purge_expired(datetime.now(timezone.utc) + timedelta(days=2)) == 1
    assert not path.exists()
    assert store.get_recording(row["id"]) is None
