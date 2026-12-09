import asyncio
from datetime import datetime, time as datetime_time, timedelta, timezone
import os
from pathlib import Path
import signal
import shutil
import time
from typing import Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo

from .camera_config import camera_password, camera_username, load_cameras
from .nvr_store import NvrStore


def schedule_seconds_remaining(policy: dict, now: datetime) -> Optional[float]:
    zone = ZoneInfo(policy["schedule_timezone"])
    local = now.astimezone(zone)
    start = datetime_time.fromisoformat(policy["schedule_start"])
    end = datetime_time.fromisoformat(policy["schedule_end"])
    allowed_days = set(policy["schedule_days"])

    if start == end:
        return 86400 - (local.hour * 3600 + local.minute * 60 + local.second) if local.weekday() in allowed_days else None
    if start < end:
        if local.weekday() in allowed_days and start <= local.time() < end:
            return max(1, (datetime.combine(local.date(), end, zone) - local).total_seconds())
        return None
    if local.weekday() in allowed_days and local.time() >= start:
        return max(1, (datetime.combine(local.date() + timedelta(days=1), end, zone) - local).total_seconds())
    previous_day = (local.weekday() - 1) % 7
    if previous_day in allowed_days and local.time() < end:
        return max(1, (datetime.combine(local.date(), end, zone) - local).total_seconds())
    return None


def motion_change_ratio(previous: bytes, current: bytes, threshold: float) -> float:
    if not previous or len(previous) != len(current):
        return 0.0
    differences = (abs(left - right) for left, right in zip(previous[::8], current[::8]))
    sampled = list(differences)
    if not sampled:
        return 0.0
    return sum(value >= threshold for value in sampled) / len(sampled)


def motion_detected(previous: bytes, current: bytes, threshold: float) -> bool:
    return motion_change_ratio(previous, current, threshold) >= 0.001


class NvrEngine:
    def __init__(self, store: Optional[NvrStore] = None, cameras=None, ffmpeg: Optional[str] = None):
        self.store = store or NvrStore()
        self.cameras = cameras or load_cameras()
        self.camera_by_id = {camera["device_id"]: camera for camera in self.cameras}
        self.ffmpeg = ffmpeg or os.getenv("FFMPEG_BIN") or shutil.which("ffmpeg")
        self.rtsp_base = os.getenv("RTSP_RECORD_BASE_URL", "rtsp://127.0.0.1:8554").rstrip("/")
        self.master = os.getenv("RTSP_CREDENTIAL_MASTER", "")
        self.max_storage_bytes = int(os.getenv("NVR_MAX_STORAGE_BYTES", str(100 * 1024**3)))
        self.segment_seconds = max(2, int(os.getenv("NVR_SEGMENT_SECONDS", "60")))
        self.tick_seconds = max(0.2, float(os.getenv("NVR_TICK_SECONDS", "1")))
        self.running = False
        self.workers: dict[str, asyncio.Task] = {}
        self.motion_watchers: dict[str, asyncio.Task] = {}
        self.motion_recordings: dict[str, asyncio.Task] = {}
        self.processes: dict[str, asyncio.subprocess.Process] = {}
        self.active_ids: dict[str, str] = {}
        self.states: dict[str, str] = {}
        self.errors: dict[str, str] = {}
        self.motion_signals: dict[str, float] = {}
        self.reserved_bytes = 0
        self.quota_lock = asyncio.Lock()
        self.background: list[asyncio.Task] = []
        self.storage_cache: Optional[dict] = None
        self.storage_cache_at = 0.0

    async def start(self):
        if not self.ffmpeg:
            raise RuntimeError("FFmpeg is required by the NVR service")
        if not self.master:
            raise RuntimeError("RTSP_CREDENTIAL_MASTER is required by the NVR service")
        self.store.initialize_policies(self.cameras)
        self.store.recover_interrupted()
        self.store.purge_expired()
        self.running = True
        for camera in self.cameras:
            camera_id = camera["device_id"]
            self.states[camera_id] = "starting"
            self.workers[camera_id] = asyncio.create_task(self._camera_worker(camera), name=f"nvr-{camera_id}")
        self.background = [
            asyncio.create_task(self._quota_monitor(), name="nvr-quota-monitor"),
            asyncio.create_task(self._retention_loop(), name="nvr-retention"),
        ]

    async def stop(self):
        self.running = False
        for process in list(self.processes.values()):
            await self._stop_process(process)
        for task in [*self.workers.values(), *self.motion_watchers.values(), *self.motion_recordings.values(), *self.background]:
            task.cancel()
        await asyncio.gather(*self.workers.values(), *self.motion_watchers.values(), *self.motion_recordings.values(), *self.background, return_exceptions=True)
        self.workers.clear()
        self.motion_watchers.clear()
        self.motion_recordings.clear()
        self.background.clear()

    def status(self):
        policies = self.store.list_policies()
        cameras = []
        for policy in policies:
            camera_id = policy["camera_id"]
            state = self.states.get(camera_id, "offline")
            cameras.append({
                "camera_id": camera_id,
                "state": state,
                "policy": policy,
                "active_recording_id": self.active_ids.get(camera_id),
                "last_error": self.errors.get(camera_id),
                "motion_signal": self.motion_signals.get(camera_id, 0.0),
            })
        counts = self.store.recording_counts()
        return {
            "service": "ready" if self.running else "stopped",
            "recording_cameras": sum(item["state"] == "recording" for item in cameras),
            "camera_count": len(cameras),
            "cameras": cameras,
            "sessions_total": counts["total"],
            "sessions_active": counts["active"],
            "storage": self.storage(),
        }

    def storage(self):
        now = time.monotonic()
        if self.storage_cache is None or now - self.storage_cache_at >= 3 or self.storage_cache["quota_bytes"] != self.max_storage_bytes:
            self.storage_cache = self.store.storage_health(self.max_storage_bytes)
            self.storage_cache_at = now
        return dict(self.storage_cache)

    async def set_policy(self, camera_id: str, policy: dict):
        saved = self.store.save_policy(camera_id, policy)
        watcher = self.motion_watchers.pop(camera_id, None)
        if watcher:
            watcher.cancel()
        return saved

    def recordings(self, camera_id=None, start=None, end=None, limit=500):
        return self.store.list_recordings(camera_id, start, end, limit)

    def recording(self, recording_id: str):
        return self.store.get_recording(recording_id)

    def file_for(self, recording: dict) -> Path:
        path = (self.store.root / recording["file_location"]).resolve()
        if self.store.root not in path.parents:
            raise ValueError("Recording path is outside the storage root")
        return path

    def rtsp_url(self, camera: dict):
        username = quote(camera_username(camera), safe="")
        password = quote(camera_password(camera, master=self.master), safe="")
        base = f"rtsp://{camera['ip_address']}:8554" if os.getenv("RANGE_CAMERA_ROUTING") == "1" else self.rtsp_base
        return f"{base}/{camera['stream']['path']}".replace("rtsp://", f"rtsp://{username}:{password}@", 1)

    async def _camera_worker(self, camera: dict):
        camera_id = camera["device_id"]
        while self.running:
            policy = self.store.get_policy(camera_id)
            mode = policy["mode"]
            if mode == "motion":
                self.states[camera_id] = "recording" if camera_id in self.motion_recordings and not self.motion_recordings[camera_id].done() else "motion_armed"
                watcher = self.motion_watchers.get(camera_id)
                if watcher is None or watcher.done():
                    self.motion_watchers[camera_id] = asyncio.create_task(self._motion_loop(camera, policy), name=f"nvr-motion-{camera_id}")
                await asyncio.sleep(self.tick_seconds)
                continue

            watcher = self.motion_watchers.pop(camera_id, None)
            if watcher:
                watcher.cancel()
            if mode == "off":
                self.states[camera_id] = "off"
                await asyncio.sleep(self.tick_seconds)
                continue
            if mode == "scheduled":
                remaining = schedule_seconds_remaining(policy, datetime.now(timezone.utc))
                if remaining is None:
                    self.states[camera_id] = "scheduled_wait"
                    await asyncio.sleep(min(30, self.tick_seconds * 5))
                    continue
                duration = min(self.segment_seconds, max(1, remaining))
            else:
                duration = self.segment_seconds
            captured = await self._record_segment(camera, policy, duration, mode)
            if not captured:
                await asyncio.sleep(min(5, self.tick_seconds * 2))

    async def _record_segment(self, camera: dict, policy: dict, duration: float, source: str):
        camera_id = camera["device_id"]
        reserve = max(256 * 1024, int(camera["stream"]["width"] * camera["stream"]["height"] * camera["stream"]["fps"] * duration * 0.025))
        async with self.quota_lock:
            if self.store.used_bytes() + self.reserved_bytes + reserve >= self.max_storage_bytes:
                self.states[camera_id] = "quota_exceeded"
                return False
            self.reserved_bytes += reserve

        recording = None
        process = None
        final_path = None
        partial_path = None
        capture_ended_at = None
        try:
            self.store.purge_expired()
            now = datetime.now(timezone.utc)
            relative = Path(camera_id) / now.strftime("%Y/%m/%d") / f"{os.urandom(12).hex()}.mp4"
            final_path = self.store.root / relative
            final_path.parent.mkdir(parents=True, exist_ok=True)
            partial_path = Path(f"{final_path}.part")
            recording = self.store.create_recording(camera_id, relative.as_posix(), source, policy["retention_days"])
            self.active_ids[camera_id] = recording["id"]
            self.states[camera_id] = "recording"
            command = [
                self.ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                "-rtsp_transport", "tcp", "-timeout", "5000000", "-i", self.rtsp_url(camera),
                "-map", "0:v:0", "-an", "-sn", "-dn", "-c:v", "copy", "-t", f"{duration:.3f}",
                "-movflags", "+faststart", "-f", "mp4", str(partial_path),
            ]
            process = await asyncio.create_subprocess_exec(command[0], *command[1:], stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
            self.processes[camera_id] = process
            _, stderr = await asyncio.wait_for(process.communicate(), timeout=duration + 20)
            capture_ended_at = datetime.now(timezone.utc)
            if partial_path.is_file() and partial_path.stat().st_size > 0 and await self._valid_video(partial_path):
                partial_path.replace(final_path)
                size = final_path.stat().st_size
                self.store.finish_recording(recording["id"], "completed", size, capture_ended_at)
                self.errors.pop(camera_id, None)
                return True
            diagnostic = stderr.decode(errors="replace").strip()
            source_url = self.rtsp_url(camera)
            if diagnostic:
                diagnostic = diagnostic.replace(source_url, "<RTSP source>")[-500:]
                self.errors[camera_id] = diagnostic
            else:
                self.errors[camera_id] = f"FFmpeg exited with status {process.returncode} or produced an invalid segment"
            if partial_path.exists():
                partial_path.unlink(missing_ok=True)
            self.store.finish_recording(recording["id"], "failed", 0)
            self.states[camera_id] = "error"
            return False
        except asyncio.CancelledError:
            if process and process.returncode is None:
                await self._stop_process(process)
            capture_ended_at = datetime.now(timezone.utc)
            if recording and partial_path and partial_path.is_file() and partial_path.stat().st_size > 0 and await self._valid_video(partial_path):
                partial_path.replace(final_path)
                self.store.finish_recording(recording["id"], "completed", final_path.stat().st_size, capture_ended_at)
            elif recording:
                if partial_path:
                    partial_path.unlink(missing_ok=True)
                self.store.finish_recording(recording["id"], "interrupted", 0)
            raise
        except (OSError, asyncio.TimeoutError):
            if process and process.returncode is None:
                await self._stop_process(process)
            if partial_path:
                partial_path.unlink(missing_ok=True)
            if recording:
                self.store.finish_recording(recording["id"], "failed", 0)
            self.states[camera_id] = "error"
            return False
        finally:
            if self.processes.get(camera_id) is process:
                self.processes.pop(camera_id, None)
            if recording:
                self.active_ids.pop(camera_id, None)
            async with self.quota_lock:
                self.reserved_bytes = max(0, self.reserved_bytes - reserve)

    async def _valid_video(self, path: Path):
        process = await asyncio.create_subprocess_exec(
            self.ffmpeg, "-nostdin", "-v", "error", "-f", "mp4", "-i", str(path),
            "-frames:v", "1", "-f", "null", "-", stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            return await asyncio.wait_for(process.wait(), timeout=10) == 0
        except asyncio.TimeoutError:
            await self._stop_process(process)
            return False

    async def _motion_loop(self, camera: dict, policy: dict):
        camera_id = camera["device_id"]
        frame_size = 96 * 54
        previous = b""
        cooldown_until = 0.0
        while self.running and self.store.get_policy(camera_id)["mode"] == "motion":
            command = [
                self.ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-rtsp_transport", "tcp",
                "-timeout", "5000000", "-i", self.rtsp_url(camera), "-an", "-vf",
                "fps=2,scale=96:54:flags=fast_bilinear,format=gray", "-f", "rawvideo", "pipe:1",
            ]
            process = await asyncio.create_subprocess_exec(command[0], *command[1:], stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            try:
                while self.running and process.stdout:
                    frame = await asyncio.wait_for(process.stdout.readexactly(frame_size), timeout=10)
                    now = asyncio.get_running_loop().time()
                    signal = motion_change_ratio(previous, frame, policy["motion_threshold"])
                    self.motion_signals[camera_id] = round(signal, 4)
                    if now >= cooldown_until and signal >= 0.001:
                        active = self.motion_recordings.get(camera_id)
                        if active is None or active.done():
                            self.motion_recordings[camera_id] = asyncio.create_task(
                                self._record_segment(camera, policy, policy["motion_clip_seconds"], "motion"),
                                name=f"nvr-motion-record-{camera_id}",
                            )
                            cooldown_until = now + policy["motion_clip_seconds"]
                    previous = frame
            except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.CancelledError):
                if process.returncode is None:
                    await self._stop_process(process)
                if not self.running or asyncio.current_task().cancelling():
                    raise asyncio.CancelledError
            finally:
                if process.returncode is None:
                    await self._stop_process(process)
            await asyncio.sleep(1)

    async def snapshot(self, camera_id: str):
        camera = self.camera_by_id.get(camera_id)
        if not camera:
            raise KeyError(camera_id)
        reserve = 256 * 1024
        async with self.quota_lock:
            if self.store.used_bytes() + self.reserved_bytes + reserve >= self.max_storage_bytes:
                raise RuntimeError("NVR storage quota reached")
            self.reserved_bytes += reserve
        try:
            folder = self.store.root / "snapshots"
            folder.mkdir(parents=True, exist_ok=True)
            final_path = folder / f"{camera_id}.jpg"
            partial_path = folder / f"{camera_id}.jpg.part"
            command = [
                self.ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-rtsp_transport", "tcp",
                "-timeout", "5000000", "-i", self.rtsp_url(camera), "-frames:v", "1", "-q:v", "3",
                "-f", "image2", str(partial_path),
            ]
            process = await asyncio.create_subprocess_exec(command[0], *command[1:], stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            try:
                status = await asyncio.wait_for(process.wait(), timeout=15)
            except asyncio.TimeoutError:
                await self._stop_process(process)
                partial_path.unlink(missing_ok=True)
                raise RuntimeError("Snapshot capture timed out") from None
            except asyncio.CancelledError:
                await self._stop_process(process)
                partial_path.unlink(missing_ok=True)
                raise
            if status != 0 or not partial_path.is_file() or partial_path.stat().st_size == 0:
                partial_path.unlink(missing_ok=True)
                raise RuntimeError("Snapshot capture failed")
            partial_path.replace(final_path)
            return final_path
        finally:
            async with self.quota_lock:
                self.reserved_bytes = max(0, self.reserved_bytes - reserve)

    async def _quota_monitor(self):
        while self.running:
            if self.store.used_bytes() >= self.max_storage_bytes:
                for process in list(self.processes.values()):
                    if process.returncode is None:
                        await self._stop_process(process)
            await asyncio.sleep(0.5)

    async def _retention_loop(self):
        while self.running:
            self.store.purge_expired()
            await asyncio.sleep(60)

    @staticmethod
    async def _stop_process(process: asyncio.subprocess.Process):
        if process.returncode is not None:
            return
        try:
            process.send_signal(signal.SIGINT)
            await asyncio.wait_for(process.wait(), timeout=5)
        except (ProcessLookupError, asyncio.TimeoutError):
            process.kill()
            await process.wait()
