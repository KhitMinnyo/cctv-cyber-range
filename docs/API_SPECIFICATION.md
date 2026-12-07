# API Specification

Base URL in Compose: `http://localhost:8000`. The OpenAPI document is served at `/openapi.json` and Swagger UI at `/docs`. Host port binding is loopback-only. **There is currently no user authentication**, so do not expose this API beyond the local operator.

## Existing REST Contract

| Method | Path | Response / behavior |
|---|---|---|
| GET | `/api/health` | API status, `network_emulation`, aggregate `rtsp_status`, RTSP Control API status, online/expected count, ONVIF service status |
| GET | `/api/overview` | Camera counts use MediaMTX readiness when configured; active labs/findings are `null` until implemented |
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

Camera JSON includes `id`, `name`, `manufacturer`, `model`, `firmware`, `ip_address`, `mac_address`, `vlan`, `location`, `profile`, `status`, inventory recording/motion defaults, actual `recording_state` and `recording_policy` when NVR is reachable, `stream_url`, canonical `rtsp_url`, `rtsp_compat_url`, `rtsp_username`, `rtsp_requires_auth`, `rtsp_status`, typed `stream_configuration` and `stream_status` objects, same-origin `hls_url`, `onvif_xaddr`, and `onvif_status`. No password or HLS authorization header is returned. The inventory `recording` boolean is not evidence of an active job.

`status`/`rtsp_status` values include `online`, `offline`, `unknown`, or `not_configured`. RTSP readiness comes from MediaMTX's Control API when `MEDIAMTX_API_URL` is configured; unknown is distinct from offline. In development without MediaMTX, DB status is used and MJPEG is explicitly synthetic.

## ONVIF SOAP Contract

Separate service base URL in Compose: `http://localhost:8081`. Per-camera endpoints:

- `/{camera_id}/onvif/device_service`: GetDeviceInformation, GetCapabilities, GetServices, GetSystemDateAndTime, GetScopes, GetHostname.
- `/{camera_id}/onvif/media_service`: GetProfiles, GetVideoSources, GetStreamUri.
- `/{camera_id}/onvif/ptz_service`: GetNodes, GetConfigurations, GetStatus, ContinuousMove, AbsoluteMove, Stop for PTZ-capable profiles.
- `GET /health`: service/discovery readiness.

SOAP uses WS-Security UsernameToken PasswordDigest or HTTP Basic with the per-camera viewer credential. UDP WS-Discovery listens on port 3702 and responds to Probe/Resolve with camera-specific endpoint UUIDs, scopes, and Device service XAddrs. WSDL retrieval and other ONVIF services are not implemented.

## Not Implemented

Arbitrary RTSP target URLs, shell/command parameters, WebSockets, user/role/auth endpoints, and lab/vulnerability CRUD do not exist. Stream start/stop and NVR policy writes use fixed allowlisted actions and require a trusted local dashboard `Origin`. The API and recorder authenticate to their internal control listeners with HMAC-derived tokens. The API has no user authentication, so any local host process can use the loopback API. Do not infer support from disabled navigation or metadata fields.
