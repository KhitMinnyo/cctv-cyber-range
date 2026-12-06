# Changelog

## Unreleased

- Added a repository development audit and explicit scope documents for camera emulation, RTSP/ONVIF, NVR, vulnerabilities, labs, deployment, and testing.
- Run Alembic migrations at API startup and safely adopt compatible unversioned Phase 1 device tables.
- Isolate backend tests in temporary SQLite storage and add migration data-preservation coverage.
- Repair the guarded reset script and bind Vite development/preview servers to loopback.
- Add dashboard search, filters, grid/list layout, API polling, and API-backed camera/offline status; disable unfinished sections.
- Report unavailable lab/findings and network emulation as unimplemented rather than successful zero counts.
- Remove generated TypeScript output files and prevent future build output from polluting the source tree.
- Add MediaMTX with 12 individual FFmpeg-published RTSP/H.264 paths, anonymous vulnerable-profile reads, authenticated secure-profile reads, and API-reported stream state.
- Verify RTSP paths and access profiles with MediaMTX v1.22.1 and FFmpeg; add an optional native RTSP interoperability test.

## 0.1.0

- Initial dashboard/API foundation with 12 seeded camera records and synthetic MJPEG feeds.
