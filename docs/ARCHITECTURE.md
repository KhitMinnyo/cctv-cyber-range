# CCTV Cyber Range Architecture

## Mission and Scope Boundary

The target is an authorized, isolated CCTV protocol and network training range. Architecture must distinguish runnable implementations from planned boundaries. The current checkout implements the control plane, manifest-driven RTSP/HLS streams, an ONVIF compatibility subset, a persistent NVR, and seven synthetic device behavior profiles with HTTP/HTTPS endpoints. Device identities still share emulator listeners; the checkout does **not** yet create per-camera IP interfaces, a lab VLAN topology, or training labs.

## Plane Diagram

```text
Operator browser
  | HTTP (loopback)                  RTSP client / VLC / FFmpeg (loopback)
  v                                  v
Nginx frontend ---> FastAPI API ---> MediaMTX <--- per-camera FFmpeg publishers
                       |                 |               ^
                       |                 +-- HLS ---------+--> API HLS proxy --> browser
                       +--> SQLite
                       +--> MediaMTX Control API (status)
                       +--> internal NVR API --> FFmpeg RTSP readers --> nvr-data volume
                                                  +--> NVR SQLite recording index
                       +--> device behavior SQLite --> HTTP/HTTPS device emulator

ONVIF client -- UDP WS-Discovery --> ONVIF service
     |                               |-- Device SOAP
     +-------------------------------|-- Media/PTZ SOAP
                                     +-- manifest + RTSP readiness

Future isolated Ubuntu range:
Kali -- VLAN 30 -- router/firewall -- VLAN 10/20 -- camera/NVR namespaces
```

## Planes and Responsibilities

| Plane | Current implementation | Boundary / future responsibility |
|---|---|---|
| Control | React/Vite/Nginx, FastAPI, SQLite/Alembic | Dashboard/API reports actual service status; future auth, audit, WebSocket, lab orchestration |
| Device | `config/device_profiles.json`, persistent device behavior SQLite, HTTP/HTTPS emulator | Per-device settings, synthetic profiles/banners/auth/service lifecycle, event stream; URL paths share one listener/IP and are not separate L2 devices |
| Media | MediaMTX, one FFmpeg publisher per camera, HLS proxy | Real generated RTSP/RTP and HLS; no camera footage or per-camera L2 endpoint |
| ONVIF | Separate FastAPI/UDP service | SOAP Device/Media subset, WS-Discovery Probe/Resolve, selected PTZ simulations; no full WSDL/event/imaging/configuration support |
| Network | Metadata-only addresses/VLANs in compatibility mode | Future dedicated Linux controller for namespaces/veth/bridges/VLAN/DHCP/DNS/routes/nftables |
| NVR | Separate FFmpeg recorder service, SQLite index and persistent media volume | Continuous/scheduled/motion policies, verified MP4 sessions, playback, snapshots, retention/quota, restart recovery; Docker deployment still needs validation |
| Security | Per-camera-derived protocol credentials; anonymous vulnerable RTSP opt-in | Future findings/scenario engine and authz; no user auth or isolation boundary in current app |
| Labs | Not implemented | Future reproducible sessions, validation/scoring, reset, Kali integration |

## Current Service Boundaries

- `stream-config`: one-shot generator that derives a MediaMTX configuration from the shared camera manifest and credential master.
- `mediamtx`: RTSP TCP, HLS, and authenticated Control API. Only RTSP/HLS ports are published to host loopback; Control API is Compose-internal.
- `stream-publisher`: supervises FFmpeg processes and can omit camera IDs configured in `CAMERA_OFFLINE_IDS`.
- `nvr`: isolated FFmpeg capture workers, motion decoders, persistent recording index/media, retention and quota monitor; only the API's HMAC-authenticated internal requests are accepted and no host port is published.
- `device-emulator`: independent per-device HTTP and HTTPS management routes, self-signed local TLS, profile-based Basic auth, persistent configuration/events, and synthetic lifecycle state. Host listener ports bind to loopback.
- `api`: database/inventory, health/status aggregation, HLS proxy, compatibility MJPEG endpoint; runs Alembic before seeding.
- `onvif`: independent SOAP and UDP discovery service; checks MediaMTX readiness before advertising/responding for cameras.
- `frontend`: static React app. HLS uses same-origin API proxy paths, keeping viewer credentials out of the browser/API response.

All compatibility-mode Compose services are on Compose's default network. This is **not** a substitute for explicit VLAN segmentation or an isolation boundary. The API does not have a Docker socket or arbitrary command execution capability.

## Configuration and Data Ownership

- `config/cameras.json` is canonical for seeded static camera properties, per-camera stream path/source/resolution/FPS, security profile, and PTZ capability.
- `config/camera_manifest.py` validates uniqueness/ranges and HMAC-derives separate publisher/viewer passwords from `RTSP_CREDENTIAL_MASTER`; the master is generated into ignored mode-600 `.env` by the installer.
- `recording_policies` and `recordings` are stored in the NVR's own persistent SQLite database. Only configured camera IDs/paths are ingestible; FFmpeg credentials are derived and are not stored in the recording index.
- `device-behavior.sqlite3` stores per-device profile/settings/service flags, connectivity/restart/time state, salted PBKDF2 management credential hashes, and a bounded event journal. Configuration export omits credential hashes/passwords.
- SQLite `devices` preserves existing rows and runtime fields. Startup migration adopts the previous unversioned table without dropping data. Existing rows are not bulk-overwritten with new manifest fields; `recording`/`motion` are inventory defaults, while `recording_state` and active policy come from the NVR service.
- ONVIF PTZ simulation is process-local and resets when the ONVIF service restarts.
- HLS URLs are same-origin API URLs. The API uses its private environment master to proxy authenticated MediaMTX playlist/segment requests and rewrites child URIs.

## State Semantics

- API process health, RTSP Control API reachability, aggregate RTSP path state, per-camera RTSP readiness, and ONVIF discovery listener readiness are separate values.
- `online`/`offline` for a camera in configured range mode reflects MediaMTX path readiness. `unknown` means status could not be read. In development without MediaMTX, RTSP is `not_configured` and synthetic MJPEG is only a compatibility fallback.
- Device service `online`, `disconnected`, and `restarting` state is per-device persistent behavior state. Disconnect also stops that camera's RTSP publisher; it does not remove a Linux interface.
- `active_labs` and `security_findings` are `null`, not fake zeroes, until those systems exist.

## Data Flow and Exposed Listeners

| Listener | Host binding | Consumer |
|---|---|---|
| Frontend HTTP 8080 | `127.0.0.1` | Browser |
| API HTTP 8000 | `127.0.0.1` | Frontend/operator |
| RTSP TCP 8554 | `127.0.0.1` | Local RTSP clients |
| HLS HTTP 8888 | `127.0.0.1` | Diagnostics; dashboard uses API proxy |
| ONVIF SOAP HTTP 8081 | `127.0.0.1` | Local ONVIF client |
| Device HTTP 8092 | `127.0.0.1` | Synthetic per-device HTTP management paths |
| Device HTTPS 8445 | `127.0.0.1` | Synthetic per-device HTTPS paths; generated self-signed cert |
| WS-Discovery UDP 3702 | `127.0.0.1` port publication | Local discovery clients; Docker multicast is unverified |

## Target Full-Range Boundary

The full Linux range is a dedicated Ubuntu VM, not macOS Docker Desktop. A future Network Controller is a separate, narrowly scoped privileged boundary; the web API submits validated declarative intent, never shell commands. The controller creates/owns namespace, veth, bridge, VLAN, DHCP/DNS, routing and firewall state, and must support inspect/cleanup/restore. Host egress and host management access are denied by default. See [NETWORK_DESIGN.md](NETWORK_DESIGN.md) and [SECURITY_MODEL.md](SECURITY_MODEL.md).

## Phase 1 Linux network boundary

The full-mode controller must be separate from FastAPI. Its privileged interface should accept fixed lifecycle operations, not commands, interface names or firewall expressions supplied by HTTP clients. This is a design requirement, not a deployed service.

`GET /api/network/desired-state` sends only `inspect` over the operator-configured `NETWORK_INSPECT_SOCKET`. It returns validated manifest identities, **not observed interfaces**, and reports HTTP 503 if the socket is absent or the inventory disagrees. To use the read-only service, run `python3 network_controller/inspect_service.py <socket-path>` with the socket inside an existing private directory (mode 0700) owned by the service user. Run the API as the same unprivileged user with the matching socket path. Neither process needs networking capabilities for this operation.
