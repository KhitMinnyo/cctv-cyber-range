# Architecture

## Phase 1

- `frontend/`: Vite, React, TypeScript and Tailwind-based responsive console.
- `backend/app/`: FastAPI endpoints, SQLAlchemy persistence, inventory seeding, and generated MJPEG source.
- `streaming/`: MediaMTX RTSP server configuration and a supervised FFmpeg publisher that emits an H.264 test-pattern stream for each camera path.
- `backend/migrations/`: Alembic baseline for the initial device table.
- `docker-compose.yml`: frontend/API containers and persistent SQLite volume. Ports are loopback-bound by default.

The frontend reads the API over `/api`. The API is the source of truth for camera identity and inventory; MJPEG feeds are generated per device on request. RTSP uses actual RTSP/RTP sessions served by MediaMTX and one FFmpeg publisher per camera path. Sources are generated test patterns, not camera footage. RTSP auth differs by profile: vulnerable-profile paths allow anonymous reads and secure-profile paths require credentials.

Application startup runs Alembic upgrades before seeding. The initial revision adopts an existing Phase 1 `devices` table after validating its required columns, so migration does not recreate the table or discard seeded rows. Backend tests use a separate temporary SQLite database. Frontend search, filters, layout, API polling, and offline state reflect the returned inventory.

## Planned modules

Independent-IP camera services, ONVIF, NVR, network controller, vulnerability and lab engines, and event/audit managers remain future milestones. Keep host networking operations outside the public API; a future controller must use typed, allowlisted operations and run in an isolated Linux environment.
