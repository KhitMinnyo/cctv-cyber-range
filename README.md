# CCTV Cyber Range

An isolated training platform foundation for CCTV security research. Phase 1 provides a FastAPI/SQLite inventory API, twelve uniquely identified camera records, animated per-camera MJPEG feeds, and a React control-room dashboard.

> **Current scope:** this is an application/protocol range, not yet a full network cyber range. RTSP is implemented as per-camera MediaMTX paths in Compose compatibility mode. Camera IP/MAC/VLAN values remain metadata; independent interfaces, ONVIF, DHCP, routing, and Kali connectivity are not implemented. See [development status](docs/DEVELOPMENT_STATUS.md).

## Quick start

Requirements: Docker Engine with Compose v2. The Compose frontend binds to `127.0.0.1:8080`, and the API binds to `127.0.0.1:8000`.

```sh
./scripts/install.sh
./scripts/start.sh
```

Open <http://localhost:8080>. API documentation is at <http://localhost:8000/docs>.

For local development without Compose, install `backend/requirements-dev.txt`, run the API with `make dev-api`, and install frontend dependencies with `npm install` in `frontend/` followed by `npm run dev`. The Vite server proxies `/api` to port 8000.

## Host support

macOS and Docker Desktop run the web/API/RTSP compatibility mode. They cannot provide the host Linux namespaces, bridges, VLAN interfaces, ARP behavior, nftables, or host networking needed by the full range. Full network emulation is targeted at a dedicated native Ubuntu Linux host/VM and is not implemented. Do not expose the services to untrusted networks.

## Current features

- Seeded twelve-camera SQLite inventory, including unique lab IP/MAC identities across VLAN 10 and 20.
- Camera list/detail/overview and health API endpoints.
- Per-camera animated synthetic MJPEG streams with live timestamps and unique camera overlays.
- Twelve actual RTSP/H.264 test-pattern streams with profile-specific anonymous/authenticated read access.
- Responsive dark dashboard with API polling, camera search, status/VLAN/recording/motion filters, grid/list views, offline indicators, and device details.
- Compose services with persistent database, loopback-only port bindings, health checks, restart policies, and container memory limits.
- Alembic-managed startup migration that adopts the existing unversioned Phase 1 device table without dropping camera records.
- Isolated backend API/migration tests and frontend interaction tests.

Compose RTSP paths are `rtsp://localhost:8554/cam-01/stream1` through `cam-12/stream1`. The streams are generated test patterns, not camera footage. Secure-profile cameras require `secure-viewer` credentials; see [RTSP/ONVIF status](docs/RTSP_ONVIF.md).

## Development

```sh
cd backend && python3 -m pip install -r requirements-dev.txt
cd ../frontend && npm install && npm test && npm run build
cd ../backend && python3 -m pytest -q
```

Status and limitations: [docs/DEVELOPMENT_STATUS.md](docs/DEVELOPMENT_STATUS.md). Audit: [docs/DEVELOPMENT_AUDIT.md](docs/DEVELOPMENT_AUDIT.md). Setup details: [docs/INSTALLATION.md](docs/INSTALLATION.md).
