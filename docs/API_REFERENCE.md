# API Reference

Base URL for local Compose: `http://localhost:8000`. Interactive OpenAPI docs: `/docs`.

| Method | Path | Behavior |
|---|---|---|
| GET | `/api/health` | API health, RTSP control plane/aggregate stream, and explicit network-emulation status |
| GET | `/api/overview` | Camera counts reflect RTSP readiness when configured; lab/findings are `null` |
| GET | `/api/cameras` | Camera inventory, RTSP/HLS URLs, stream settings, and MediaMTX status |
| GET | `/api/cameras/{device_id}` | Return camera by ID (case-insensitive), including ONVIF XAddr/status |
| GET | `/api/cameras/{device_id}/mjpeg` | Synthetic MJPEG compatibility feed when RTSP is not configured |
| GET | `/api/cameras/{device_id}/hls/{resource}` | MediaMTX HLS playlist/segment proxy; injects per-camera auth server-side |

When MediaMTX is configured, hls.js plays its authenticated HLS rendition of the RTSP stream through the same-origin API proxy. Otherwise development mode uses synthetic MJPEG. Camera records include unique viewer username, RTSP/HLS URLs, stream settings, RTSP status, PTZ capability, and ONVIF XAddr/status. The API proxy injects viewer credentials internally; no per-camera password or Authorization header is returned to the browser. This API is unauthenticated and must remain loopback-bound. RTSP/ONVIF paths do not provide camera-IP interfaces.

ONVIF SOAP/WS-Discovery runs on a separate listener at `http://localhost:8081`; UDP discovery listens on port 3702. Docker multicast behavior has not been verified.

`active_labs` and `security_findings` are `null` until those engines exist; `vulnerable_profiles` is only the number of records with a vulnerable profile label.
