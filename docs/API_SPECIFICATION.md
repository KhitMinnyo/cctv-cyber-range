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

Camera JSON includes `id`, `name`, `manufacturer`, `model`, `firmware`, `ip_address`, `mac_address`, `vlan`, `location`, `profile`, `status`, `recording`, `motion`, `stream_url`, canonical `rtsp_url`, `rtsp_compat_url`, `rtsp_username`, `rtsp_requires_auth`, `rtsp_status`, typed `stream_configuration` and `stream_status` objects, same-origin `hls_url`, `onvif_xaddr`, and `onvif_status`. No password or HLS authorization header is returned.

`status`/`rtsp_status` values include `online`, `offline`, `unknown`, or `not_configured`. RTSP readiness comes from MediaMTX's Control API when `MEDIAMTX_API_URL` is configured; unknown is distinct from offline. In development without MediaMTX, DB status is used and MJPEG is explicitly synthetic.

## ONVIF SOAP Contract

Separate service base URL in Compose: `http://localhost:8081`. Per-camera endpoints:

- `/{camera_id}/onvif/device_service`: GetDeviceInformation, GetCapabilities, GetServices, GetSystemDateAndTime, GetScopes, GetHostname.
- `/{camera_id}/onvif/media_service`: GetProfiles, GetVideoSources, GetStreamUri.
- `/{camera_id}/onvif/ptz_service`: GetNodes, GetConfigurations, GetStatus, ContinuousMove, AbsoluteMove, Stop for PTZ-capable profiles.
- `GET /health`: service/discovery readiness.

SOAP uses WS-Security UsernameToken PasswordDigest or HTTP Basic with the per-camera viewer credential. UDP WS-Discovery listens on port 3702 and responds to Probe/Resolve with camera-specific endpoint UUIDs, scopes, and Device service XAddrs. WSDL retrieval and other ONVIF services are not implemented.

## Not Implemented

Other camera/NVR configuration writes, WebSockets, user/role/auth endpoints, and lab/vulnerability CRUD endpoints do not exist. Stream start/stop is the only camera write action; it accepts only fixed allowlisted actions, requires a trusted local dashboard `Origin`, accepts no shell/command parameters, and the API authenticates to the internal publisher control listener with an HMAC-derived token. The API has no user authentication, so any local host process can use the loopback API. Do not infer support from disabled navigation or metadata fields.
