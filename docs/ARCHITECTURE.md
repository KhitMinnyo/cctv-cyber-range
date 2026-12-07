# Architecture

## Current Compatibility Architecture

- `frontend/`: Vite, React, TypeScript and Tailwind-based responsive console.
- `backend/app/`: FastAPI endpoints, SQLAlchemy persistence, inventory seeding, and generated MJPEG source.
- `streaming/`: MediaMTX RTSP server configuration and a supervised FFmpeg publisher that emits an H.264 test-pattern stream for each camera path.
- `config/cameras.json`: canonical camera/stream/PTZ configuration; `config/camera_manifest.py` validates IDs/addresses/paths and derives unique credentials from a local master key.
- `backend/app/onvif_service.py`: isolated ONVIF SOAP and UDP WS-Discovery service, deployed separately from the public dashboard API.
- `backend/migrations/`: Alembic baseline for the initial device table.
- `docker-compose.yml`: config generator, MediaMTX, publisher, API, ONVIF, frontend, and persistent SQLite/media-config volumes. Published host ports bind to loopback.

The frontend reads the API over `/api`. In Compose mode hls.js plays authenticated HLS remuxed from the MediaMTX RTSP path; synthetic MJPEG is a development fallback only when RTSP is not configured. RTSP sources are camera-specific FFmpeg test patterns, not camera footage. ONVIF SOAP and UDP WS-Discovery run in a separate ASGI service.

Application startup runs Alembic upgrades before seeding. The initial revision adopts an existing Phase 1 `devices` table after validating its required columns, so migration does not recreate the table or discard seeded rows. Backend tests use a separate temporary SQLite database. The camera manifest drives the seed, RTSP paths/auth/publisher settings, and ONVIF metadata. Frontend HLS playback uses a same-origin API proxy that injects per-camera credentials server-side; status comes from MediaMTX readiness when configured.

## Planned modules

Independent-IP camera interfaces, camera HTTP management, NVR, network controller, vulnerability and lab engines, and event/audit managers remain future milestones. Keep host networking operations outside the public API; a future controller must use typed, allowlisted operations and run in an isolated Linux environment.
