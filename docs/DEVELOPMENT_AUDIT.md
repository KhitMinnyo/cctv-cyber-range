# Development Audit

Audit date: 2026-12-05. Repository inspected at commit `cb5e872` (`First Release`); the worktree was clean before this task. The local ignored SQLite databases were inspected read-only. No host network configuration was changed.

## Phase 2A Reassessment

Reassessment date: 2026-12-06, at commit `2afa574` (`Adding features`). Worktree was clean before this task. This is the current baseline for Phase 2A; historical audit findings below are retained for chronology.

### Current State

- RTSP uses MediaMTX and 12 real RTSP paths. Each is published by a distinct FFmpeg process, but all use the same profile-wide publisher identity; secure cameras share one viewer identity/password. Sources are hardcoded `testsrc2` patterns at 640x360/5 FPS, with hue as the only per-camera difference.
- RTSP URLs and MediaMTX readiness are exposed by the API. The API's main `status` remains the SQLite value; all seeded rows are online. The dashboard still displays a separate FastAPI-generated MJPEG scene instead of RTSP-derived browser video.
- MediaMTX and RTSP Compose wiring exists and host ports bind to loopback. YAML and MediaMTX config were validated previously, but no Compose image build/start has been run because Docker is absent.
- There is no ONVIF service, WS-Discovery, SOAP/Device/Media endpoint, PTZ, or ONVIF authentication.
- No actual per-camera IP/MAC interfaces, DHCP/DNS, VLAN/routing, firewall, NVR, or Kali network exists. These remain Linux-host milestones and no host network changes are authorized or attempted.

### Phase 2A Risks / Debt at Reassessment Start

| Priority | Finding | Impact |
|---|---|---|
| High | Camera `status` is not derived from RTSP readiness. | API health and UI can report online while MediaMTX or an individual path is unavailable. There is no health aggregation or operator-controlled offline simulation. |
| High | RTSP credentials are shared by profile and not unique per camera. | Does not meet per-camera identity/auth requirements; credential rotations are coarse-grained. |
| Medium | Camera source, resolution, FPS, and path configuration are duplicated/hardcoded. | Inventory/profile changes can drift from MediaMTX path/auth config and publisher process settings. |
| Medium | Browser view renders the unrelated synthetic MJPEG endpoint. | RTSP playback is not integrated into the user-facing live view. |
| High | ONVIF/WS-Discovery is absent. | Camera discovery and device/media interoperability requirements are unmet. |
| Medium | Compose lacks `.dockerignore` and MediaMTX/publisher health checks. | Host `node_modules` can contaminate frontend image builds; startup health may be green with unavailable RTSP paths. |
| Low | Frontend test fixture profile flags/count disagree with seed data. | CAM-08/CAM-11 auth state and vulnerable-profile count do not reflect the actual 3-secure/9-vulnerable seed. |
| Low | Vulnerability documentation says profile labels have no behavior. | RTSP already applies profile-dependent read access, so documentation is contradictory. |

### Phase 2A Implementation Boundary

Implement camera source configuration and unique RTSP reader/publisher identities from one inventory manifest; enable an explicit offline toggle; make health report API and stream subsystem separately; expose the actual RTSP-derived browser stream where available; and add a dedicated ONVIF SOAP + WS-Discovery service with locally testable protocol tests. No host namespaces, bridges, firewall, multicast host routing, or privileged network changes are included. Docker multicast behavior remains unverified here.

### Phase 2A Changes and Validation

- `config/cameras.json` now drives seed attributes, per-camera RTSP paths, source pattern/hue, resolution/FPS, PTZ capability, and ONVIF response details.
- RTSP publisher/viewer credentials are unique per camera and role, derived from a 64-hex local master key. At the Phase 2A reassessment, anonymous vulnerable-profile reads used an operator-wide opt-in; Phase 6 replaces that with explicit per-device scenario activation through MediaMTX external auth. Offline simulation uses `CAMERA_OFFLINE_IDS`.
- The UI now plays authenticated HLS from MediaMTX through a same-origin API proxy; the proxy keeps camera passwords out of frontend/API response data and rewrites MediaMTX playlist segment URLs.
- RTSP and ONVIF status are reported separately from API health. ONVIF SOAP uses per-camera WS-Security UsernameToken digest/Basic auth; UDP discovery supports Probe/Resolve; PTZ is simulated only for selected manifest cameras.
- Verified native MediaMTX/FFmpeg, HLS proxy, offline transition, ONVIF SOAP via independent `onvif-zeep`, and UDP Probe via the independent `WSDiscovery` parser. Compose and Docker multicast remain unverified because Docker is absent.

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

## Next Work at Audit Time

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
- Implemented after the initial audit: actual MediaMTX/FFmpeg RTSP streams with 12 paths, per-camera authentication, opt-in profile-based anonymous reads, API stream status, and tested RTSP interoperability. This remains compatibility mode and does not give each camera an independent IP interface.
- Phase 2A extension: manifest-driven per-camera sources/credentials, offline simulation, RTSP-derived HLS browser playback through a same-origin credential proxy, and a separate authenticated ONVIF SOAP/WS-Discovery/PTZ service are now implemented and covered by protocol tests.
- Native Playwright/Chromium E2E now verifies actual HLS video decode for all 12 dashboard feeds and per-camera UI lifecycle control; Docker Compose browser playback remains unverified.
- Verification: 15 backend tests (including native RTSP integration), 4 frontend tests, production build, generated MediaMTX config validation, and security-package audit pass. Compose runtime and Docker multicast remain blocked by the environment.
- Phase 4 continuation: a separate FFmpeg NVR now records actual configured RTSP media with continuous/scheduled/frame-difference motion modes, durable SQLite sessions/files, playback/snapshots, retention and quota controls, and restart recovery. Native integration records two then all twelve camera streams; Docker startup still needs verification.
- Phase 5 continuation: seven synthetic device profiles now have persistent settings/service state, HTTP/HTTPS management endpoints, credential hashing, service/network/restart lifecycle controls, event notifications, and configuration import/export. Independent HTTP/HTTPS clients verify all profile families; path identities still share listener IPs. Current backend suite: 47 passed; frontend: 12 passed/build passed.
- Remaining constraints: no independent camera IP interfaces or Linux L2/L3 emulation; ONVIF WSDL hosting/full service set is partial; vulnerability findings and labs remain unimplemented.
