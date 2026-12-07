# Development Status

Last updated: 2026-12-06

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
- Vulnerable anonymous RTSP access is off by default; `ENABLE_VULNERABLE_RTSP=true` explicitly opts in for vulnerable-profile paths.
- hls.js plays MediaMTX HLS from the same RTSP streams. FastAPI proxies playlists and segments and injects credentials server-side.
- Separate ONVIF service supports WS-Discovery Probe/Resolve; Device/Media SOAP operations; WS-Security UsernameToken digest and Basic auth; stream profiles/URIs; PTZ simulation on configured cameras.
- Compose definitions for one-shot MediaMTX config generation, MediaMTX, FFmpeg publisher, API, ONVIF, and frontend, with loopback-only published ports.
- Alembic schema adoption, migration-safe SQLite startup, audit, and deployment/testing docs.

## Feature Truth Table

| Feature | State |
|---|---|
| 12 camera IDs, model/profile/stream manifest | Implemented and tested |
| RTSP DESCRIBE/SETUP/PLAY and unique camera credentials | Implemented; native MediaMTX + FFmpeg interoperability-tested |
| Per-camera source, resolution, FPS | Implemented; decoded frame dimensions tested |
| Camera offline status/simulation | Implemented; 11-online/1-offline integration tested |
| Browser RTSP-derived playback | Implemented using authenticated MediaMTX HLS through API proxy; HLS playlist/segment verified. No real browser/Playwright test. |
| ONVIF WS-Discovery Probe/Resolve | Implemented; real loopback UDP packets tested and parsed with `WSDiscovery` package |
| ONVIF Device/Media, capabilities, stream URI, auth | Implemented subset; independently tested using `onvif-zeep`/Zeep |
| PTZ simulation | Implemented for CAM-02/06/11; Zeep GetNodes/Configurations/Move/Status tested |
| Anonymous vulnerable RTSP | Opt-in only; default-off configuration tested |
| Independent IP/MAC interfaces and true VLAN/L2/L3 | Not implemented; current addresses are metadata |
| ONVIF WSDL hosting, events/imaging/config writes/full PTZ | Not implemented |
| HTTP/HTTPS camera management services | Not implemented |
| NVR ingest/record/retention/playback | Not implemented |
| Vulnerability findings engine, labs, scoring | Not implemented |
| User auth, audit/event storage, WebSockets | Not implemented |
| Docker Compose image build/start | Config authored; not run because Docker is unavailable |
| Docker Desktop multicast | Not verified; UDP mapping does not guarantee multicast traversal |
| Playwright | Not implemented; current UI tests use Vitest/jsdom |

## Verification Results

- Backend full suite with `MEDIAMTX_BIN`/`FFMPEG_BIN`: 15 passed.
- RTSP integration: all 12 unique paths/auth identities ready; FFmpeg playback and dimensions verified; HLS playlist/segment proxied; one offline camera transitioned to offline status.
- ONVIF: SOAP, WSSE auth/replay handling, Probe/Resolve, Device/Media/stream URI, and PTZ covered. Independent Zeep SOAP client and WSDiscovery parser tests passed.
- Frontend: 4 Vitest/jsdom tests passed; TypeScript/Vite build passed; `npm audit` reported zero vulnerabilities.
- Generated MediaMTX configuration validated; Compose YAML parsed; shell syntax and `git diff --check` passed.
- Compose build/start, VLC, Docker multicast, and Linux network integration were not run.

## Next Phase

Validate deployment with Docker on a supported host and verify WS-Discovery/ONVIF with independent clients in the Compose environment. Then implement true per-camera Linux network namespaces/interfaces/VLAN/firewall/DHCP/DNS only on a dedicated Linux VM after explicit approval for privileged networking. NVR, camera HTTP management, labs, and broader vulnerability scenarios remain future work.

See [DEVELOPMENT_AUDIT.md](DEVELOPMENT_AUDIT.md), [RTSP_ONVIF.md](RTSP_ONVIF.md), and [TESTING.md](TESTING.md).
