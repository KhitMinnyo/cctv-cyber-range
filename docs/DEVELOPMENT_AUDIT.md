# Development Audit

Audit date: 2026-12-05. Repository inspected at commit `cb5e872` (`First Release`); the worktree was clean before this task. The local ignored SQLite databases were inspected read-only. No host network configuration was changed.

## Environment

- macOS Darwin 27.2, arm64; 24 GiB RAM.
- Python 3.9.6; Node.js 26.14.0; npm 11.21.3.
- Docker/Compose, FFmpeg, iproute2, nftables, and dnsmasq are unavailable.
- Consequently Compose runtime, Linux namespaces, VLAN/ARP behavior, RTSP/ONVIF interoperability, and Kali connectivity cannot be verified here.

## Existing Architecture

- `frontend/`: React 18, TypeScript, Vite, Tailwind base, React Router, and a dark responsive dashboard.
- `backend/app/`: FastAPI, SQLAlchemy, SQLite, a twelve-camera seed, read-only inventory/overview routes, and generated MJPEG frames.
- `backend/migrations/`: one Alembic migration for the `devices` table.
- `docker-compose.yml`: API + static Nginx frontend, persistent SQLite volume, loopback port mappings, health checks, and memory limits.
- `scripts/`: install/start/stop/reset/backup/health-check shell scripts.

## Verified Existing Behavior

- Read-only inspection found 12 rows in the ignored local `data/cctv-range.db`, and no `alembic_version` table. This file was not modified by the audit.
- Baseline API suite run against a temporary database: 3 passed.
- Frontend production build passed; `npm audit` reported 0 vulnerabilities.
- Compose could not be run because Docker is absent.
- The API exposes `/api/health`, `/api/overview`, `/api/cameras`, camera details, and synthetic multipart MJPEG. Camera IP/MAC/VLAN values are metadata only.

## Findings

| Priority | Finding | Evidence / impact |
|---|---|---|
| High | Local app startup creates tables outside Alembic. | `Base.metadata.create_all()` in the lifespan creates an unversioned schema; a later initial migration attempts to create `devices` again. The existing local DB is in this exact state. Adopt legacy tables in the initial migration and make migrations the startup schema authority. |
| High | Reset script is incomplete. | `scripts/reset.sh` asks for confirmation but ends without a Compose command; confirmation does not reset the volume. |
| Medium | Vite binds to all interfaces in local development. | `frontend/package.json` passes `--host 0.0.0.0` for dev and preview, contrary to loopback-only guidance. |
| Medium | Dashboard controls/statuses overstate behavior. | Search/filter/layout controls are inert; all navigation links change only the heading; camera status and recent events include hardcoded values; inventory is fetched only once. |
| Medium | Tests share the default persistent SQLite file. | TestClient starts the real application against global `DATABASE_URL`; tests can seed or otherwise alter local state. |
| Low | Health response describes a host limitation inaccurately. | `network_emulation` says `not_available_on_macos` although network emulation is not implemented on any host. |
| Low | TypeScript build outputs are tracked. | `vite.config.js`, declaration output, and `.tsbuildinfo` files are committed alongside the TypeScript config/source and can become stale. |

## Feature Inventory at Audit Time

| Feature | State |
|---|---|
| Camera metadata inventory, details API, dashboard, generated MJPEG | Implemented; baseline backend test and frontend build passed |
| Real independently addressed camera services | Not implemented |
| RTSP, MediaMTX, FFmpeg, ONVIF | Not implemented |
| Linux namespaces, bridges, VLAN, DHCP, DNS, routing, firewall, Kali | Not implemented; blocked for runtime validation on this macOS host |
| NVR recording/playback | Not implemented |
| Vulnerability findings and hands-on labs | Not implemented; `profile` values are metadata only |
| User authentication, audit log, WebSocket state | Not implemented |
| Docker Compose runtime | Configuration exists; not tested because Docker is absent |

## Next Work

1. Implement ONVIF services with independent discovery/client validation.
2. Implement network namespaces/bridges/VLAN/DHCP/DNS/firewall in a dedicated Linux VM after explicit approval for host-level networking changes.
3. Add NVR recording, then controlled vulnerability profiles and labs on top of actual isolated services.

## Audit Fixes in This Continuation

- Resolved: startup now runs Alembic; the initial migration adopts a compatible existing `devices` table, checks required columns/indexes, and refuses a destructive downgrade.
- Resolved: backend tests use a temporary DB and migration tests verify 12 legacy rows survive adoption.
- Resolved: reset command now runs only after exact confirmation; it was not executed during this task.
- Resolved: Vite dev/preview bind to loopback.
- Resolved: search, filters, grid/list layout, periodic inventory refresh, offline status, and enabled navigation views are API-backed; unimplemented sections are disabled.
- Resolved: health and overview no longer report macOS-only networking limitation or fake zero lab/findings counts.
- Resolved: TypeScript build no longer emits tracked JavaScript/declaration/build-info artifacts; generated stale files were removed.
- Implemented after the initial audit: actual MediaMTX/FFmpeg RTSP streams with 12 paths, profile-based read authentication, API stream status, and tested RTSP interoperability. This remains compatibility mode and does not give each camera an independent IP interface.
