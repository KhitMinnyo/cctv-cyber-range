# API Reference

Base URL for local Compose: `http://localhost:8000`. Interactive OpenAPI docs: `/docs`.

| Method | Path | Behavior |
|---|---|---|
| GET | `/api/health` | API health and explicit `network_emulation: not_implemented` status |
| GET | `/api/overview` | Camera counts and vulnerable-profile metadata; unimplemented labs/findings are `null` |
| GET | `/api/cameras` | List seeded camera records and feed URLs |
| GET | `/api/cameras/{device_id}` | Return one camera by ID (case-insensitive) |
| GET | `/api/cameras/{device_id}/mjpeg` | Multipart JPEG stream for an online camera |

Browser feeds are synthetic multipart MJPEG. Camera records also include `rtsp_url`, `rtsp_status`, and `rtsp_requires_auth`. RTSP URLs are populated only when `RTSP_PUBLIC_BASE_URL` is configured; status is queried from MediaMTX when `MEDIAMTX_API_URL` is configured. RTSP paths do not represent camera-IP networking. ONVIF, camera HTTP/HTTPS management, write operations, and independent interfaces are not implemented.

`active_labs` and `security_findings` are `null` until those engines exist; `vulnerable_profiles` is only the number of records with a vulnerable profile label.
