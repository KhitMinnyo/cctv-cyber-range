# Development Status

Last updated: 2026-12-05

## Environment

- OS/architecture: macOS Darwin 27.2, arm64; 24 GiB RAM.
- Python: 3.9.6. Node.js/npm: 26.14.0 / 11.21.3.
- Docker/Compose, FFmpeg, iproute2, nftables, and dnsmasq are unavailable.
- Native Linux namespace, VLAN, ARP, and nftables operations are unsupported here; none were attempted.

## Current Phase

The existing Phase 1 foundation is audited and stabilized. The dashboard now has working inventory search/filters, grid/list layout, 5-second API refresh, and API-backed connection/camera status. Unimplemented navigation is disabled. Application startup upgrades SQLite through Alembic; compatible unversioned Phase 1 tables are adopted without dropping camera data. Tests use isolated temporary databases.

## Feature Truth Table

| Feature | State |
|---|---|
| FastAPI health/overview/camera list/detail | Implemented and tested |
| 12 unique camera inventory records | Implemented and tested; addresses are metadata |
| Synthetic camera MJPEG | Implemented and tested; not RTSP or real camera footage |
| Dashboard search, filters, grid/list, API polling | Implemented and frontend-tested |
| Alembic startup migration, existing schema adoption, safe downgrade refusal | Implemented and migration-tested with 12 rows preserved |
| Compose configuration | Authored; build/start blocked because Docker is absent |
| Reset script confirmation | Implemented; destructive confirmation path not executed |
| Independent HTTP/HTTPS camera services | Not implemented |
| RTSP / MediaMTX / FFmpeg publishing | Not implemented |
| ONVIF / WS-Discovery | Not implemented |
| Real interfaces, IP/MAC, VLAN, DHCP, DNS, routing, ARP, firewall | Not implemented |
| Kali connectivity | Not implemented |
| NVR ingest, recording, playback | Not implemented |
| Vulnerability behavior/findings and hands-on labs | Not implemented; profile values are labels only |
| Authentication, audit log, event persistence, WebSocket updates | Not implemented |
| Playwright browser tests | Not implemented; current frontend tests use Vitest/jsdom |

## Verification Results

- Backend: `.venv/bin/python -m pytest -q` -> 5 passed.
- Backend also verified from `backend/` working directory -> 5 passed.
- Frontend: `npm test` -> 3 passed.
- Frontend: `npm run build` -> TypeScript check and Vite build passed.
- Frontend: `npm audit` -> zero vulnerabilities.
- Alembic test starts from a legacy ORM-created, unversioned device table and verifies all 12 rows remain after upgrade.
- Isolated API smoke test: health reports `network_emulation: not_implemented`; 12 unique IP/MAC records load; labs and findings are `null`, while the 9 vulnerable profile labels are counted separately.
- `bash -n scripts/*.sh` and `git diff --check` -> passed.
- Docker Compose, RTSP/ONVIF interoperability, and network connectivity tests -> not run; required tools/environment unavailable.

## Next Milestone

Implement actual RTSP/ONVIF services and test with independent clients in a supported container/Linux environment. Real layer-2/3 emulation requires a dedicated Linux VM and explicit approval before privileged network modifications. NVR, controlled vulnerability scenarios, and labs depend on those services and isolation controls.

See [DEVELOPMENT_AUDIT.md](DEVELOPMENT_AUDIT.md) and [TESTING.md](TESTING.md) for audit findings and detailed coverage.
