# Development Status

Last updated: 2026-12-09

## Environment

- macOS Darwin 27.2, arm64; 24 GiB RAM.
- Python 3.9.6; Node.js/npm 26.14.0 / 11.21.3.
- Docker Desktop/Compose is available via `scripts/docker-env.sh`. System FFmpeg, iproute2, nftables, and dnsmasq are unavailable.
- RTSP integration used a checksum-verified MediaMTX v1.22.1 native binary and the FFmpeg binary from `imageio-ffmpeg`.
- No host routes, interfaces, firewall rules, namespaces, or privileged network changes were made.

## Implemented

- Phase 1 FastAPI/SQLite camera inventory and React dashboard with search, filters, layout switching, and live API state.
- Canonical `config/cameras.json` drives camera seed metadata, per-camera RTSP paths, synthetic source hue, resolution/FPS, profile, and PTZ capability.
- Twelve actual RTSP H.264 streams via MediaMTX; per-camera/purpose usernames/passwords are HMAC-derived from a random local master key.
- Offline simulation via `CAMERA_OFFLINE_IDS`; MediaMTX readiness drives API, overview, camera and ONVIF online state.
- Per-camera authenticated start/stop through an internal publisher-control listener; that control port is not published to the host, accepts only fixed allowlisted actions, and API writes require a trusted dashboard Origin.
- Vulnerable behavior is off by default; security scenario activation requires an explicit loopback-lab acknowledgement and is scoped to a single device.
- hls.js plays MediaMTX HLS from the same RTSP streams. FastAPI proxies playlists and segments and injects credentials server-side.
- Separate ONVIF service supports WS-Discovery Probe/Resolve; Device/Media SOAP operations; WS-Security UsernameToken digest and Basic auth; stream profiles/URIs; PTZ simulation on configured cameras.
- Compose definitions for one-shot MediaMTX config generation, MediaMTX, FFmpeg publisher, NVR, API, ONVIF, and frontend; host ports remain loopback-only and NVR has no published control port.
- Separate NVR service with per-camera FFmpeg ingest jobs, continuous/scheduled/pixel-motion policies, persistent SQLite recording index/media volume, authenticated API proxy, byte-range playback, snapshots, retention, quotas, and filesystem health.
- Synthetic device behavior service with seven persistent profiles, dual HTTP/HTTPS listeners, per-device authentication/configuration/events/service state, device lifecycle controls, configuration import/export, and ONVIF service gating.
- Explicitly gated security scenario catalog with real HTTP/HTTPS, ONVIF, and anonymous RTSP behavior, per-device reset, protocol verifiers, and findings backed by actual response/frame evidence.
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
| Anonymous RTSP | Off by default; per-device scenario uses external auth and actual decoded-frame verification |
| Independent IP/MAC interfaces and true VLAN/L2/L3 | Not implemented; current addresses are metadata |
| ONVIF WSDL hosting, events/imaging/config writes/full PTZ | Not implemented |
| Synthetic HTTP/HTTPS camera management | Implemented with profile-specific transport/auth behavior and path-based per-device identities |
| Seven device profiles, persistent settings, credentials, lifecycle/events, configuration export/import | Implemented and tested with independent HTTP/HTTPS clients |
| Security scenario activation, verification, evidence-backed findings, reset | Implemented/tested for protocol behaviors; incorrect VLAN remains blocked until Phase 3 |
| NVR ingest/record/retention/playback | Implemented; native RTSP records verified for two simultaneous cameras and all 12 |
| Scenario findings with protocol evidence/remediation | Implemented; learner lab engine present; see `backend/tests/test_lab_engine.py` |
| User auth, central audit log, WebSockets | Not implemented; bounded device/scenario event evidence is persisted |
| Docker Compose image build/start | Passed on arm64 Docker Desktop; see [runtime evidence](COMPOSE_REVIEW.md) |
| Docker Desktop multicast | Not verified; UDP mapping does not guarantee multicast traversal |
| Playwright browser integration | Implemented for RTSP HLS playback and per-camera stream controls; Docker-hosted E2E remains untested |

## Verification Results

- Backend full suite with `MEDIAMTX_BIN`/`FFMPEG_BIN`: 50 passed, including native RTSP, NVR, device HTTP/HTTPS, ONVIF, and security-scenario integration.
- RTSP integration: all 12 paths decoded with per-camera credentials; bad/anonymous/cross-camera and publisher auth rejected; camera frames/labels change; alias works; HLS playlist/segment proxied; one camera stopped and reconnected.
- ONVIF: SOAP, WSSE auth/replay handling, Probe/Resolve, Device/Media/stream URI, and PTZ covered. Independent Zeep SOAP client and WSDiscovery parser tests passed.
- Frontend: 18 Vitest/jsdom tests passed; TypeScript/Vite build passed; `npm audit` reported zero vulnerabilities.
- Browser E2E: 2 Playwright/Chromium tests passed against native MediaMTX, FFmpeg, FastAPI and Vite. All 12 video elements decoded; camera stop/start control was verified in-browser.
- NVR integration: two simultaneous recordings and all 12 were decoded; byte-range playback, JPEG snapshots, scheduled capture, actual frame-difference motion capture, quota refusal/live cutoff, and SQLite/media restart recovery passed. Unit tests verified expiry deletion.
- Device integration: independent HTTP/HTTPS clients exercised all seven profiles, per-device Basic credentials, transport restrictions, service banners, read-only misconfiguration, device health, restart/disconnect, SSE events, and NVR identity. Store/API tests verified settings and credential persistence, profile/service isolation, and export/import.
- Security scenario integration: the anonymous RTSP scenario was enabled on CAM-01 only, independently decoded with FFmpeg while CAM-02 remained anonymous-denied, verified as a finding, then reset and rechecked as denied. HTTP scenario tests cover default/weak credentials, insecure HTTP, information disclosure, weak config writes/reset, exposed service, and NVR config disclosure/remediation. VLAN scenario reports blocked rather than simulated.
- Generated MediaMTX configuration validated; Compose YAML parsed; shell syntax and `git diff --check` passed.
- Desired network manifest validation confirmed five non-overlapping segments and camera IP/VLAN membership; no Linux interfaces or routes were created.
- The [Compose deployment review](COMPOSE_REVIEW.md) supersedes earlier Docker-unavailable notes. TLS-key permissions, VLC, Docker multicast traversal and Linux network integration remain unverified.

## Next Phase

Prioritize publisher headroom and repeated per-camera frame checks; then validate Docker-hosted browser playback and host multicast traversal. True per-camera IP/L2/L3 isolation still requires a dedicated Linux VM and explicit approval for privileged networking; the VLAN scenario remains blocked until then.

See [DEVELOPMENT_AUDIT.md](DEVELOPMENT_AUDIT.md), [RTSP_ONVIF.md](RTSP_ONVIF.md), and [TESTING.md](TESTING.md).

## Phase 1 Linux network boundary

The desired-state manifest assigns VLAN 30 to the attacker subnet without changing any camera assignment. No Ubuntu controller, privileged lifecycle test, Kali result or packet-isolation evidence is claimed by this reconciliation. Phase 1 remains open.

The disconnected Linux prototype (`network_controller/linux_range.py`) now generates a manifest-based topology and includes a foreground provisioning path for anonymous network namespaces, a VLAN-filtering bridge, isolated endpoint ports and a deny-all routed baseline. No physical NIC is accepted. Only its preview and command construction have been tested locally. Kernel application, crash cleanup, permitted service flows, DHCP/DNS, per-camera services and Kali attachment remain unverified or outstanding. The read-only FastAPI route still reports manifest state only.
