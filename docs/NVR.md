# NVR

## Architecture

The NVR is a separate `nvr` Compose service. It owns its FFmpeg processes, a SQLite index at `/recordings/index.sqlite3`, and MP4/JPEG files under the persistent `nvr-data` volume. It has no published host port. FastAPI exposes a same-origin proxy and authenticates to the recorder with an HMAC-derived internal token; the main API never launches FFmpeg.

Each configured camera has an independent worker. Continuous and scheduled policies rotate real RTSP input into MP4 sessions. Motion policy opens a low-resolution grayscale RTSP decode and compares successive frames; it records a clip on pixel change and does not use the camera inventory's `motion` boolean as an event. The configured camera path and derived viewer credential are the only allowed RTSP inputs.

FFmpeg writes each session to a `.part` file. After capture, the service decodes a frame to validate the media, atomically renames the file, then marks the session complete and stores size/end time. The persistent index stores camera ID, start/end, relative file location, size, status, source, and retention deadline. On restart, finalized files are reconciled; incomplete files are removed and their rows marked interrupted. Saved per-camera policies survive restarts.

## Policies And Storage

- `continuous`: repeated independent MP4 sessions; cameras with the manifest `recording` default enabled start continuous, others start off.
- `scheduled`: weekday/time window in an IANA timezone; defaults to UTC. Windows spanning midnight are supported.
- `motion`: 2 FPS downscaled grayscale frame-difference detection and a configurable post-trigger clip. There is no pre-roll.
- `off`: no capture or motion detector process.
- Retention defaults to 14 days (`NVR_RETENTION_DAYS`) and can be configured per camera from 1 to 365 days. An expiry loop deletes the media and its index row.
- `NVR_MAX_STORAGE_BYTES` defaults to 100 GiB. New jobs reserve estimated segment space; a quota monitor also stops active capture when indexed and in-progress media reaches the limit. At quota, new sessions wait rather than deleting unexpired evidence.
- Storage status reports recorder usage, quota percentage, filesystem free/total bytes, and low-space/quota state. This is filesystem monitoring, not SMART/device-health telemetry.
- Snapshot requests extract a real JPEG from the selected RTSP path and replace that camera's latest snapshot.

## API

Internal recorder endpoints require `X-NVR-Token`; only `/health` is unauthenticated inside Compose. The main API exposes:

- `GET /api/nvr/status` and `GET /api/nvr/storage` for live policies, camera job states, quota, and filesystem status.
- `GET /api/nvr/recordings?camera_id=&start=&end=&limit=` for the recording index and timeline selection.
- `GET /api/nvr/recordings/{id}/media` for MP4 playback with byte-range seeking.
- `PUT /api/nvr/cameras/{id}/policy` for fixed policy updates, limited to a trusted local dashboard origin.
- `GET /api/nvr/cameras/{id}/snapshot` for a fresh JPEG snapshot.

The dashboard shows actual recorder state, policy controls, schedule/time filters, recording list and playback, snapshots, and storage usage. Inventory `recording` remains a default-policy setting and is not reported as an active recording.

## Verification And Limits

Native integration tests start MediaMTX and the existing synthetic publishers, record two cameras concurrently, decode and play files, scale to all 12, exercise scheduled and motion-triggered jobs, request snapshots/ranges through both the recorder and main API proxy, test pre-start and active-job quota enforcement, and restart the service to verify index recovery. Store tests cover expiry deletion and interrupted file cleanup.

Docker Compose image build/start is not verified on the current macOS host because Docker is unavailable. The NVR image installs FFmpeg and timezone data; validate its container health, named-volume permissions, and resource usage on a Docker-capable host before production use. Audio is currently omitted; recordings preserve the configured video stream with codec copy.
