# API Reference

Base URL for local Compose: `http://localhost:8000`. Interactive OpenAPI docs: `/docs`.

| Method | Path | Behavior |
|---|---|---|
| GET | `/api/health` | API health and explicit `network_emulation: not_implemented` status |
| GET | `/api/overview` | Camera counts and vulnerable-profile metadata; unimplemented labs/findings are `null` |
| GET | `/api/cameras` | List seeded camera records and feed URLs |
| GET | `/api/cameras/{device_id}` | Return one camera by ID (case-insensitive) |
| GET | `/api/cameras/{device_id}/mjpeg` | Multipart JPEG stream for an online camera |

Feeds are synthetic and served over HTTP multipart MJPEG. `active_labs` and `security_findings` are `null` until those engines exist; `vulnerable_profiles` is only the number of records with a vulnerable profile label. RTSP, ONVIF, authentication, write operations, and device service endpoints are not available yet.
