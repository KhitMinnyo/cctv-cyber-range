# Development Status

Last updated: 2026-12-05

## Environment

- OS/architecture: macOS Darwin 27.2, arm64.
- Memory: 24 GiB.
- Python: 3.9.6.
- Node.js/npm: 26.14.0 / 11.21.3.
- Docker and Docker Compose: not installed; container build/run cannot be verified here.
- `ffmpeg`, `ip`, `nft`, and `dnsmasq`: unavailable on this host.
- Linux namespaces, VLAN, ARP, and nftables: unsupported in this macOS execution environment.

## Phase 1 checklist

- [x] Repository structure, backend/frontend foundations, Compose files.
- [x] SQLAlchemy device table and Alembic baseline.
- [x] Idempotent seed for twelve unique inventory records.
- [x] FastAPI health, overview, camera list/detail, and live MJPEG endpoints.
- [x] React dashboard and responsive live camera inventory.
- [x] API tests authored and executed: 3 passed.
- [x] Backend and frontend dependencies installed; production frontend build succeeds.
- [x] Initial Alembic migration applied successfully to a clean SQLite database.
- [x] Local API smoke test: health endpoint, 12 camera records across VLAN metadata 10/20, and multipart MJPEG stream verified.
- [x] Built frontend preview returned HTTP 200 with the expected page title.
- [x] `npm audit`: zero reported vulnerabilities.
- [x] Shell script syntax and `git diff --check` pass.
- [ ] Docker Compose build/start and health checks. Blocked: Docker absent.
- [ ] RTSP/MediaMTX, ONVIF, NVR, Kali connectivity, and Linux network provisioning. Not implemented.

## Feature truth table

| Feature | State |
|---|---|
| Dashboard, API, SQLite camera inventory | Implemented; backend tests and live API smoke test pass |
| Twelve unique camera records | Implemented; verified by test and API smoke test |
| Continuous browser feed | Synthetic MJPEG implemented; stream headers and frame bytes verified |
| Docker Compose packaging | Authored; not run because Docker is unavailable |
| Independent network interfaces and real VLAN/IP/MAC provisioning | Not implemented |
| RTSP / MediaMTX | Not implemented |
| ONVIF discovery/device/media | Not implemented |
| DHCP, DNS, routing, nftables and Kali network | Not implemented |
| NVR recording and playback | Not implemented |
| Labs, vulnerability engine, authentication | Not implemented |

## Verification Commands

- `.venv/bin/python -m pytest -q` -> 3 passed.
- `npm run build` -> TypeScript check and Vite production build passed.
- `npm audit` -> zero vulnerabilities.
- `DATABASE_URL=sqlite:///./data/migration-check.db .venv/bin/alembic -c backend/alembic.ini upgrade head` -> initial migration applied.
- Local Uvicorn smoke test -> `/api/health` OK, 12 camera records returned, and MJPEG multipart headers/frame boundary received.
- `npm run preview -- --port 4173` smoke test -> HTTP 200.
- Docker Compose build/start -> not run; Docker CLI is absent on this host.
