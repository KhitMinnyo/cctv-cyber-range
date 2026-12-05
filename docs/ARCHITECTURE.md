# Architecture

## Phase 1

- `frontend/`: Vite, React, TypeScript and Tailwind-based responsive console.
- `backend/app/`: FastAPI endpoints, SQLAlchemy persistence, inventory seeding, and generated MJPEG source.
- `backend/migrations/`: Alembic baseline for the initial device table.
- `docker-compose.yml`: frontend/API containers and persistent SQLite volume. Ports are loopback-bound by default.

The frontend reads the API over `/api`. The API is the source of truth for camera identity and inventory; feeds are generated per device on request. The current camera image is a procedurally rendered synthetic scene, not captured video and not a camera protocol emulator.

## Planned modules

Device manager, protocol camera service, NVR, network controller, MediaMTX streaming, vulnerability and lab engines, and event/audit managers remain future milestones. Keep host networking operations outside the public API; a future controller must use typed, allowlisted operations and run in an isolated Linux environment.
