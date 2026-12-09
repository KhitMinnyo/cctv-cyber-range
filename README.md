# CCTV Cyber Range

## Synthetic CCTV video scenes

The stream publisher renders a separate deterministic scene for each camera in `config/cameras.json`. The camera's `stream.pattern` selects a preset from `streaming/scenes.py`; the checked-in manifest assigns all 12 presets across the feeds. Presets define a scene's wall/floor palette and location label. Each FFmpeg stream adds perspective details, a moving person-like silhouette, scheduled colored object, channel/location and wall-clock overlays, low-level sensor noise and lens vignette. Scene geometry and event-style overlays are rendered into the encoded frames, so RTSP, HLS and NVR recordings receive the same synchronized video. Camera IDs and per-camera phase keep the generated video repeatable across restarts.

The `MOTION` badge is synthetic visual scene metadata, not a motion detector or an event emitted by the device-emulator/API. Runtime event generation is not currently integrated with this publisher. Camera scenes can be changed by editing each camera's `stream.pattern`; supported presets are listed in `streaming/scenes.py`. Unknown pattern names fall back deterministically by camera ID.

The stream publisher uses optional clips from `streaming/assets/` when a mapped file is present, and falls back to the generated scene when it is absent. The mapping is in `streaming/publisher.py`; each input is looped and normalized to the camera's configured dimensions and frame rate before publishing. Before redistributing or using supplied footage, record each clip's source and license/permission in `streaming/assets/ASSETS-LICENSES.md`; file presence alone does not establish usage rights. The asset directory is copied into the stream-publisher image at build time, so rebuild that service after adding or replacing clips.

An isolated training platform for CCTV security research. It includes a FastAPI/SQLite camera inventory, twelve configured stream identities, MediaMTX RTSP/HLS, a limited ONVIF service, a persistent NVR, a synthetic device behavior service, and a React control-room dashboard.

> **Current scope:** the application/protocol stack includes a persistent NVR and an evidence-backed security scenario engine for synthetic device behaviors. This is not yet a full network cyber range: the `10.10.x.x` IP/MAC/VLAN inventory and `config/network.json` describe desired state only; independent interfaces, DHCP, routing, and Kali connectivity are not implemented. Docker Desktop deployment was exercised; one camera failed a playback sample despite green health checks. Multicast traversal remains unverified. See the [Compose review](docs/COMPOSE_REVIEW.md). See [development status](docs/DEVELOPMENT_STATUS.md).

## Quick start

Requirements: Docker Engine with Compose v2 and OpenSSL. `scripts/install.sh` generates a private `.env` credential master on first setup. Dashboard/API/RTSP/HLS/ONVIF/device-emulator ports bind to `127.0.0.1`; the NVR has no host-published control port and stores media in the persistent `nvr-data` volume.

```sh
./scripts/install.sh
./scripts/start.sh
```

Open <http://localhost:8080>. API documentation is at <http://localhost:8000/docs>.

Use `scripts/show-camera-credentials.py CAM-03` to display a camera's unique RTSP/ONVIF viewer credentials locally. The dashboard plays the MediaMTX HLS rendition of the same FFmpeg-published RTSP stream in browsers with Media Source support. Security scenarios default off. To activate one, explicitly set `ENABLE_SECURITY_SCENARIOS=true`, `SCENARIO_LAB_ISOLATION_ACK=ISOLATED_LOOPBACK_LAB`, and a local `SCENARIO_LAB_ID` in `.env`, then activate the selected device/scenario from Vulnerabilities. RTSP anonymous access is enforced dynamically per device by the external MediaMTX auth callback, never by a global anonymous toggle.

Device management credentials are distinct; inspect their initial derived value with `scripts/show-device-credentials.py CAM-03`. The device emulator exposes per-device paths on loopback HTTP port 8092 and HTTPS port 8445. HTTPS uses a generated self-signed certificate. Management credential changes are stored as salted hashes and do not rotate RTSP/ONVIF credentials.

Open camera details to stop or restart that camera's FFmpeg publisher independently; other camera streams remain active. This action is available only when the internal publisher-control service is healthy.

For local development without Compose, install `backend/requirements-dev.txt`, run the API with `make dev-api`, and install frontend dependencies with `npm install` in `frontend/` followed by `npm run dev`. The Vite server proxies `/api` to port 8000.

## Host support

macOS and Docker Desktop can run the web/API/RTSP/HLS/ONVIF, NVR, and synthetic device emulator containers; Compose build, stop and start passed on the reviewed arm64 Mac. The device emulator gives each identity its own persisted profile and protocol path but not an individual IP/interface. Docker Desktop cannot provide the host Linux namespaces, bridges, VLAN interfaces, ARP behavior, nftables, or host networking needed by the full range; multicast behavior is also unverified. Do not expose the services to untrusted networks.

## Current features

- Seeded twelve-camera SQLite inventory, including unique lab IP/MAC identities across VLAN 10 and 20.
- Camera list/detail/overview and health API endpoints.
- Per-camera animated synthetic MJPEG streams with live timestamps and unique camera overlays.
- Twelve actual RTSP/H.264 generated CCTV scenes with camera labels/timestamps and unique per-camera authentication; anonymous RTSP is possible only through explicit per-device scenario activation.
- Per-camera unique RTSP publisher/viewer usernames and passwords derived from a local master key; resolution/FPS/source/path/PTZ capabilities come from `config/cameras.json`.
- Camera offline simulation through `CAMERA_OFFLINE_IDS`; API and dashboard status read MediaMTX stream readiness.
- ONVIF Device/Media SOAP operations, per-camera WS-Security credentials, PTZ simulation on capable profiles, and UDP WS-Discovery.
- MediaMTX HLS browser playback sourced from the same streams.
- Separate NVR service ingests configured RTSP paths with independent FFmpeg jobs, writes verified segmented MP4 files, and recovers its SQLite recording index after restart.
- Continuous, timezone-aware scheduled, and decoded-frame motion-triggered policies; recording timeline/search, byte-range playback, RTSP snapshots, retention, storage quota enforcement, and filesystem health reporting.
- NVR camera indicators report live recorder state rather than the inventory's recording policy flag.
- Seven synthetic device behavior profiles, persistent per-device configuration/service state, HTTP and HTTPS management, profile-specific authentication/banners, time sync, restart/disconnect, service enable/disable, credential rotation, event journal/SSE, and configuration export/import.
- Nine controlled security scenarios with explicit lab gating, per-device activation/reset, protocol verification, remediation guidance, and findings created only from observed behavior. VLAN segmentation scenario stays blocked until the real Phase 3 network plane exists.
- Responsive dark dashboard with API polling, camera search, status/VLAN/recording/motion filters, grid/list views, offline indicators, and device details.
- Compose services with persistent database, loopback-only port bindings, health checks, restart policies, and container memory limits.
- Alembic-managed startup migration that adopts the existing unversioned Phase 1 device table without dropping camera records.
- Isolated backend API/migration tests and frontend interaction tests.
- Native-process Playwright/Chromium E2E tests verify that all twelve RTSP-derived browser feeds decode and per-camera dashboard stop/reconnect works.

Compose RTSP paths are `rtsp://localhost:8554/cam-01/stream1` through `cam-12/stream1`; aliases `camera01/stream1` through `camera12/stream1` preserve the requested IDs. Sources are generated per-camera hallway scenes with moving elements, labels, and timestamps, not recorded footage. Each camera has unique credentials; discover them with the local helper above. ONVIF Device service URLs are returned in camera details. The UDP discovery service listens on port 3702, but Docker Desktop multicast behavior is unverified. Compose path identities do not create per-camera IP interfaces.

## Development

```sh
cd backend && python3 -m pip install -r requirements-dev.txt
cd ../frontend && npm install && npm test && npm run build
cd ../backend && python3 -m pytest -q
```

The browser E2E suite requires the backend test dependencies, Playwright Chromium (`cd frontend && npx playwright install chromium`), and a local MediaMTX binary: `MEDIAMTX_BIN=/path/to/mediamtx npm run test:e2e` from `frontend/`.

Architecture and next steps: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md), and [docs/DEPLOYMENT_MODES.md](docs/DEPLOYMENT_MODES.md). NVR design: [docs/NVR.md](docs/NVR.md). Device behaviors: [docs/DEVICE_BEHAVIOR.md](docs/DEVICE_BEHAVIOR.md). Scenario behavior/evidence: [docs/VULNERABILITY_ENGINE.md](docs/VULNERABILITY_ENGINE.md). API/security contracts: [docs/API_SPECIFICATION.md](docs/API_SPECIFICATION.md) and [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md). Current verified state: [docs/DEVELOPMENT_STATUS.md](docs/DEVELOPMENT_STATUS.md) and [docs/TESTING.md](docs/TESTING.md).
