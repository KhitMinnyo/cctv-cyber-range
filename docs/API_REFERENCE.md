# API Reference

Base URL for local Compose: `http://localhost:8000`. Interactive OpenAPI docs: `/docs`.

| Method | Path | Behavior |
|---|---|---|
| GET | `/api/health` | Health and compatibility-mode status |
| GET | `/api/overview` | Dashboard counts derived from persisted inventory |
| GET | `/api/cameras` | List seeded camera records and feed URLs |
| GET | `/api/cameras/{device_id}` | Return one camera by ID (case-insensitive) |
| GET | `/api/cameras/{device_id}/mjpeg` | Multipart JPEG stream for an online camera |

Feeds are synthetic and served over HTTP multipart MJPEG. RTSP, ONVIF, authentication, write operations, and device service endpoints are not available yet.
