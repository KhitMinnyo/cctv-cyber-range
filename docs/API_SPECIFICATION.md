# API Specification

Base URL in Compose: `http://localhost:8000`. The OpenAPI document is served at `/openapi.json` and Swagger UI at `/docs`. Host port binding is loopback-only. **There is currently no user authentication**, so do not expose this API beyond the local operator.

## Existing REST Contract

| Method | Path | Response / behavior |
|---|---|---|
| GET | `/api/health` | API status, `network_emulation`, aggregate `rtsp_status`, RTSP Control API status, online/expected count, ONVIF service status |
| GET | `/api/overview` | Camera counts use MediaMTX readiness; active labs remain `null`; `security_findings` counts verified open scenario findings |
| GET | `/api/cameras` | List camera records, live status, stream settings, RTSP URL/username/auth requirement/status, same-origin HLS URL, ONVIF XAddr/status |
| GET | `/api/cameras/{device_id}` | Same fields for a case-insensitive camera ID |
| GET | `/api/cameras/{device_id}/mjpeg` | Synthetic multipart MJPEG compatibility fallback; not RTSP media |
| GET | `/api/cameras/{device_id}/hls/{resource:path}` | Authenticated MediaMTX HLS proxy. Validates camera/path, injects per-camera Basic auth upstream, rewrites nested playlist references and forwards MediaMTX session query values |
| POST | `/api/cameras/{device_id}/stream/stop` | Stop one camera's FFmpeg publisher through the authenticated internal publisher-control API |
| POST | `/api/cameras/{device_id}/stream/start` | Start/reconnect one camera's FFmpeg publisher through the authenticated internal publisher-control API |
| GET | `/api/nvr/status` | Live recorder service, per-camera policy/job state, and storage summary |
| GET | `/api/nvr/storage` | Media quota and filesystem free/total bytes/health |
| GET | `/api/nvr/recordings?camera_id=&start=&end=&limit=` | Indexed actual recording sessions for timeline/search |
| GET | `/api/nvr/recordings/{recording_id}/media` | MP4 media proxy with byte-range seeking |
| GET | `/api/nvr/cameras/{device_id}/snapshot` | Capture and return a JPEG snapshot from the configured RTSP source |
| PUT | `/api/nvr/cameras/{device_id}/policy` | Update fixed `off`, `continuous`, `scheduled`, or `motion` policy; requires trusted local dashboard Origin |
| GET | `/api/devices` | List 12 cameras plus synthetic `NVR-01` behavior state/profile/services |
| GET | `/api/devices/{device_id}` | Per-device profile, persistent configuration, service state, and HTTP/HTTPS URLs |
| GET | `/api/devices/export` | Versioned JSON configuration export; credentials are excluded |
| POST | `/api/devices/import` | Validated atomic configuration import; requires trusted local dashboard Origin |
| PUT | `/api/devices/{device_id}/config` | Update allowlisted hostname/device metadata/timezone/NTP settings |
| PUT | `/api/devices/{device_id}/credentials` | Rotate that device's management Basic-auth credentials; password is stored as salted PBKDF2 hash |
| PUT | `/api/devices/{device_id}/profile` | Select one of seven synthetic profiles and reset profile-default service states |
| PUT | `/api/devices/{device_id}/services` | Enable/disable profile-supported HTTP, HTTPS, RTSP, ONVIF, or event services |
| POST | `/api/devices/{device_id}/restart` | Restart one device behavior identity and its configured RTSP publisher |
| POST | `/api/devices/{device_id}/network/disconnect` / `/connect` | Persist virtual connectivity state and stop/restart the camera RTSP publisher |
| GET | `/api/devices/{device_id}/events` | Read bounded persistent per-device lifecycle/configuration event log |
| GET | `/api/security/scenarios?device_id=` | Scenario catalog, preconditions, activation availability, and per-device lifecycle/verification state |
| POST | `/api/security/scenarios/{scenario_id}/activate` | Enable one synthetic behavior on one configured device; requires explicit isolated-lab runtime and trusted dashboard Origin |
| POST | `/api/security/scenarios/{scenario_id}/deactivate` | Reset a scenario/device pair and resolve its open findings |
| POST | `/api/security/scenarios/{scenario_id}/verify` | Run a fixed protocol probe against the configured device and record actual evidence |
| GET | `/api/findings?device_id=&status=&limit=` | Verified scenario findings with evidence and remediation metadata |

Camera JSON includes `id`, `name`, `manufacturer`, `model`, `firmware`, `ip_address`, `mac_address`, `vlan`, `location`, RTSP security `profile`, synthetic `device_profile`/`device_profile_label`, `device_state`, `device_services`, management HTTP/HTTPS URLs, `status`, inventory recording/motion defaults, actual `recording_state` and `recording_policy` when NVR is reachable, `stream_url`, canonical `rtsp_url`, `rtsp_compat_url`, `rtsp_username`, `rtsp_requires_auth`, `rtsp_status`, typed `stream_configuration` and `stream_status` objects, same-origin `hls_url`, `onvif_xaddr`, and `onvif_status`. No password or HLS authorization header is returned. The inventory `recording` boolean is not evidence of an active job.

`status`/`rtsp_status` values include `online`, `offline`, `unknown`, or `not_configured`. RTSP readiness comes from MediaMTX's Control API when `MEDIAMTX_API_URL` is configured; unknown is distinct from offline. In development without MediaMTX, DB status is used and MJPEG is explicitly synthetic.

## ONVIF SOAP Contract

Separate service base URL in Compose: `http://localhost:8081`. Per-camera endpoints:

- `/{camera_id}/onvif/device_service`: GetDeviceInformation, GetCapabilities, GetServices, GetSystemDateAndTime, GetScopes, GetHostname.
- `/{camera_id}/onvif/media_service`: GetProfiles, GetVideoSources, GetStreamUri.
- `/{camera_id}/onvif/ptz_service`: GetNodes, GetConfigurations, GetStatus, ContinuousMove, AbsoluteMove, Stop for PTZ-capable profiles.
- `GET /health`: service/discovery readiness.

SOAP uses WS-Security UsernameToken PasswordDigest or HTTP Basic with the per-camera viewer credential. UDP WS-Discovery listens on port 3702 and responds to Probe/Resolve with camera-specific endpoint UUIDs, scopes, and Device service XAddrs. WSDL retrieval and other ONVIF services are not implemented.

## Synthetic Device Protocol Contract

Compose publishes the device emulator on loopback at `http://localhost:8092/devices/{device_id}` and `https://localhost:8445/devices/{device_id}`. HTTPS uses a generated self-signed certificate. Device routes include `/health`, `/device/info`, `/device/config`, `/device/time`, `/services`, `/device/restart`, `/events`, and `/events/stream`. Reads/writes use per-device HTTP Basic credentials by default. Anonymous behavior, including information disclosure, only exists while its explicit scenario is active. Secure profiles are HTTPS-only; legacy profiles are HTTP-only. Management credential changes do not rotate the separate RTSP or ONVIF credentials.

The device paths provide independent persisted behavior but still share a listener/IP. Network disconnect disables device endpoints and stops/restarts the RTSP publisher; it is not a Linux interface or VLAN operation. See [DEVICE_BEHAVIOR.md](DEVICE_BEHAVIOR.md) for the profile matrix and boundaries.

## Not Implemented

Arbitrary RTSP target URLs, shell/command parameters, WebSockets, user/role/auth endpoints, and lab/session CRUD do not exist. Scenario activation is limited to fixed catalog entries and a configured device ID; the VLAN scenario remains blocked until real network emulation exists. Stream start/stop, NVR policy, device administration, and scenario lifecycle writes require a trusted local dashboard `Origin`. The API and recorder authenticate to their internal control listeners with HMAC-derived tokens. The API has no user authentication, so any local host process can use the loopback API. Do not infer independent IP/VLAN behavior from device paths; that requires the Phase 3 network plane.
