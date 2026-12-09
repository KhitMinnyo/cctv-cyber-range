# Changelog

## Unreleased

- Added a repository development audit and explicit scope documents for camera emulation, RTSP/ONVIF, NVR, vulnerabilities, labs, deployment, and testing.
- Run Alembic migrations at API startup and safely adopt compatible unversioned Phase 1 device tables.
- Isolate backend tests in temporary SQLite storage and add migration data-preservation coverage.
- Repair the guarded reset script and bind Vite development/preview servers to loopback.
- Add dashboard search, filters, grid/list layout, API polling, and API-backed camera/offline status; disable unfinished sections.
- Report unavailable lab/findings and network emulation as unimplemented rather than successful zero counts.
- Remove generated TypeScript output files and prevent future build output from polluting the source tree.
- Consolidate camera model/source/profile metadata in a validated manifest; derive unique per-camera/purpose publisher and viewer credentials from a private master key.
- Add MediaMTX with 12 FFmpeg-published RTSP/H.264 paths, per-camera source settings, offline simulation, and opt-in anonymous vulnerable-profile reads.
- Add MediaMTX HLS playback through a same-origin authenticated API proxy; keep HLS secrets out of API responses.
- Add an ONVIF Device/Media SOAP subset, WS-Discovery Probe/Resolve, WS-Security authentication, and PTZ simulation for supported cameras.
- Add authenticated HLS proxying so browser credentials are injected server-side and MediaMTX session/segment paths remain same-origin.
- Report ONVIF health/discovery readiness and keep camera/RTSP/ONVIF status distinct from API process health.
- Add an authenticated per-camera publisher control API and dashboard stop/start action without exposing its listener on host ports.
- Add Playwright/Chromium native-process E2E coverage proving all twelve RTSP-derived HLS feeds decode in-browser and individual camera stop/reconnect works.
- Validate MediaMTX/FFmpeg and ONVIF with protocol integration tests; see [Docker Desktop runtime results](docs/COMPOSE_REVIEW.md) for separate Compose evidence.

## 0.1.0

- Initial dashboard/API foundation with 12 seeded camera records and synthetic MJPEG feeds.
