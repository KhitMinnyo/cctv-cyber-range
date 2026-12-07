# Development Status

Last updated: 2026-12-07

## Environment

- macOS Darwin 27.2, arm64; 24 GiB RAM.
- Python 3.9.6; Node.js/npm 26.14.0 / 11.21.3.
- Docker/Compose, system FFmpeg, iproute2, nftables, and dnsmasq are unavailable.
- RTSP integration used a checksum-verified MediaMTX v1.22.1 native binary and the FFmpeg binary from `imageio-ffmpeg`.
- No host routes, interfaces, firewall rules, namespaces, or privileged network changes were made.

## Implemented

- Phase 1 FastAPI/SQLite camera inventory and React dashboard with search, filters, layout switching, and live API state.
- Canonical `config/cameras.json` drives camera seed metadata, per-camera RTSP paths, synthetic source hue, resolution/FPS, profile, and PTZ capability.
- Twelve actual RTSP H.264 streams via MediaMTX; per-camera/purpose usernames/passwords are HMAC-derived from a random local master key.
- Offline simulation via `CAMERA_OFFLINE_IDS`; MediaMTX readiness drives API, overview, camera and ONVIF online state.
- Per-camera authenticated start/stop through an internal publisher-control listener; that control port is not published to the host, accepts only fixed allowlisted actions, and API writes require a trusted dashboard Origin.
- Vulnerable anonymous RTSP access is off by default; `ENABLE_VULNERABLE_RTSP=true` explicitly opts in for vulnerable-profile paths.
- hls.js plays MediaMTX HLS from the same RTSP streams. FastAPI proxies playlists and segments and injects credentials server-side.
- Separate ONVIF service supports WS-Discovery Probe/Resolve; Device/Media SOAP operations; WS-Security UsernameToken digest and Basic auth; stream profiles/URIs; PTZ simulation on configured cameras.
- Compose definitions for one-shot MediaMTX config generation, MediaMTX, FFmpeg publisher, NVR, API, ONVIF, and frontend; host ports remain loopback-only and NVR has no published control port.
- Separate NVR service with per-camera FFmpeg ingest jobs, continuous/scheduled/pixel-motion policies, persistent SQLite recording index/media volume, authenticated API proxy, byte-range playback, snapshots, retention, quotas, and filesystem health.
- Synthetic device behavior service with seven persistent profiles, dual HTTP/HTTPS listeners, per-device authentication/configuration/events/service state, device lifecycle controls, configuration import/export, and ONVIF service gating.
- Desired network manifest for the requested five `10.10.x.x` segments; camera addresses and VLAN assignments are checked against it but remain unprovisioned metadata.
- Alembic schema adoption, migration-safe SQLite startup, audit, and deployment/testing docs.

## Feature Truth Table

| Feature | State |
|---|---|
| 12 camera IDs, model/profile/stream manifest | Implemented and tested |
| RTSP DESCRIBE/SETUP/PLAY and unique camera credentials | Implemented; all 12 main paths and camera01 alias read with native FFmpeg |
| Per-camera scene, label/timestamp, resolution, FPS | Implemented; camera-distinct/changing decoded frames and dimensions tested |
| Camera offline/shutdown/reconnect | Implemented via environment simulation and individual API controls; one camera stop/start while other 11 stay online is integration-tested |
| Browser RTSP-derived playback | Implemented using authenticated MediaMTX HLS through API proxy; Chromium Playwright test decodes all 12 streams |
| ONVIF WS-Discovery Probe/Resolve | Implemented; real loopback UDP packets tested and parsed with `WSDiscovery` package |
| ONVIF Device/Media, capabilities, stream URI, auth | Implemented subset; independently tested using `onvif-zeep`/Zeep |
| PTZ simulation | Implemented for CAM-02/06/11; Zeep GetNodes/Configurations/Move/Status tested |
| Anonymous vulnerable RTSP | Opt-in only; default-off configuration tested |
| Independent IP/MAC interfaces and true VLAN/L2/L3 | Not implemented; current addresses are metadata |
| ONVIF WSDL hosting, events/imaging/config writes/full PTZ | Not implemented |
| Synthetic HTTP/HTTPS camera management | Implemented with profile-specific transport/auth behavior and path-based per-device identities |
| Seven device profiles, persistent settings, credentials, lifecycle/events, configuration export/import | Implemented and tested with independent HTTP/HTTPS clients |
| NVR ingest/record/retention/playback | Implemented; native RTSP records verified for two simultaneous cameras and all 12 |
| Vulnerability findings engine, labs, scoring | Not implemented |
| User auth, audit/event storage, WebSockets | Not implemented |
| Docker Compose image build/start | Config authored; not run because Docker is unavailable |
| Docker Desktop multicast | Not verified; UDP mapping does not guarantee multicast traversal |
| Playwright browser integration | Implemented for RTSP HLS playback and per-camera stream controls; Docker-hosted E2E remains untested |

## Verification Results

- Backend full suite with `MEDIAMTX_BIN`/`FFMPEG_BIN`: 47 passed, including native RTSP, NVR, device HTTP/HTTPS, and ONVIF integration.
- RTSP integration: all 12 paths decoded with per-camera credentials; bad/anonymous/cross-camera and publisher auth rejected; camera frames/labels change; alias works; HLS playlist/segment proxied; one camera stopped and reconnected.
- ONVIF: SOAP, WSSE auth/replay handling, Probe/Resolve, Device/Media/stream URI, and PTZ covered. Independent Zeep SOAP client and WSDiscovery parser tests passed.
- Frontend: 12 Vitest/jsdom tests passed; TypeScript/Vite build passed; `npm audit` reported zero vulnerabilities.
- Browser E2E: 2 Playwright/Chromium tests passed against native MediaMTX, FFmpeg, FastAPI and Vite. All 12 video elements decoded; camera stop/start control was verified in-browser.
- NVR integration: two simultaneous recordings and all 12 were decoded; byte-range playback, JPEG snapshots, scheduled capture, actual frame-difference motion capture, quota refusal/live cutoff, and SQLite/media restart recovery passed. Unit tests verified expiry deletion.
- Device integration: independent HTTP/HTTPS clients exercised all seven profiles, per-device Basic credentials, transport restrictions, service banners, read-only misconfiguration, device health, restart/disconnect, SSE events, and NVR identity. Store/API tests verified settings and credential persistence, profile/service isolation, and export/import.
- Generated MediaMTX configuration validated; Compose YAML parsed; shell syntax and `git diff --check` passed.
- Desired network manifest validation confirmed five non-overlapping segments and camera IP/VLAN membership; no Linux interfaces or routes were created.
- NVR/device-emulator Docker images and Compose startup, volume/TLS permissions, VLC, Docker multicast, and Linux network integration were not run because Docker is unavailable.

## Next Phase

Validate the NVR and device-emulator images, named-volume permissions, TLS certificate lifecycle, resource usage, and independent ONVIF behavior with Docker on a supported host. True per-camera IP/L2/L3 isolation still requires a dedicated Linux VM and explicit approval for privileged networking. Security scenarios/findings and labs remain future work.

See [DEVELOPMENT_AUDIT.md](DEVELOPMENT_AUDIT.md), [RTSP_ONVIF.md](RTSP_ONVIF.md), and [TESTING.md](TESTING.md).
