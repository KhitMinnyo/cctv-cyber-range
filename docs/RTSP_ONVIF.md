# RTSP and ONVIF

## RTSP

MediaMTX serves TCP RTSP on `127.0.0.1:8554` in Compose compatibility mode. FFmpeg publishes one configured source per camera from `config/cameras.json`. Paths, resolution, FPS, hue/source parameters, and PTZ capability are loaded from this shared manifest.

```text
rtsp://localhost:8554/cam-01/stream1
...
rtsp://localhost:8554/cam-12/stream1
```

Compatibility aliases `camera01/stream1` through `camera12/stream1` are also configured, while the existing `cam-01` path format is retained.

Each camera has a distinct publisher username, viewer username, and password. Passwords are HMAC-derived from `RTSP_CREDENTIAL_MASTER`, which `scripts/install.sh` creates in a mode-600 `.env`. View credentials locally with:

```sh
python3 scripts/show-camera-credentials.py CAM-03
```

RTSP readers must use those credentials by default. Anonymous reads are available only through the explicit per-device `anonymous-rtsp` security scenario after the isolated-loopback acknowledgement is enabled. MediaMTX uses an authenticated callback into the device behavior service for each authorization decision. `CAMERA_OFFLINE_IDS=CAM-03,CAM-12` in `.env` stops publishers for those cameras; MediaMTX readiness, API status, dashboard status, and overview counts then report the paths offline.

The API reports per-camera `rtsp_url`, viewer username, `rtsp_status`, configured resolution/FPS, and `rtsp_requires_auth`. `/api/health` separately reports `rtsp_control_api`, aggregate RTSP status, online count, and expected count.

The dashboard uses hls.js to play the MediaMTX HLS rendition of each RTSP source through a same-origin API proxy. The API injects credentials server-side rather than returning them to the browser and rewrites playlist segment paths/MediaMTX session query values to same-origin proxy paths. The API remains unauthenticated, so keep its port loopback-bound.

Example playback after viewing local credentials:

```sh
ffmpeg -rtsp_transport tcp -i 'rtsp://viewer-cam-03:CAMERA_PASSWORD@localhost:8554/cam-03/stream1' -frames:v 1 frame.jpg
```

VLC accepts the same URI. Streams are generated camera-specific test patterns, not recorded footage. Compose URLs are path-based compatibility identities, not distinct camera IP interfaces.

## ONVIF

The separate `onvif` Compose service implements a limited ONVIF Network Video Transmitter profile:

- UDP WS-Discovery Probe and Resolve responses identify each configured camera and its Device service XAddr.
- Device service: `GetDeviceInformation`, `GetCapabilities`, `GetServices`, `GetSystemDateAndTime`, `GetScopes`, and `GetHostname`.
- Media service: `GetProfiles`, `GetVideoSources`, and `GetStreamUri`; returned stream URI points to the configured RTSP path.
- PTZ service is advertised for cameras marked `ptz: true` in the manifest; it supports `GetNodes`, `GetConfigurations`, `GetStatus`, `ContinuousMove`, `AbsoluteMove`, and `Stop` using an in-memory motion simulation.
- Device SOAP requests accept HTTP Basic or WS-Security UsernameToken PasswordDigest authentication with the same per-camera viewer identity. Discovery itself is unauthenticated by design.

The ONVIF HTTP service is loopback-published at port 8081 and WS-Discovery UDP at port 3702. Docker Desktop multicast delivery is unverified and may not cross its VM/bridge. Native Docker Compose multicast and external ONVIF clients have not been tested in this environment. The Linux network controller and per-camera IP interfaces remain unimplemented, so the advertised XAddrs use the configured `ONVIF_PUBLIC_BASE_URL` compatibility address.

WSDL retrieval, event services, imaging, configuration writes, firmware management, and full PTZ mechanics are not implemented. This is an interoperable protocol subset, not a complete camera firmware emulator.

## Verification

- MediaMTX v1.22.1 native binary and FFmpeg tested playback of all 12 RTSP paths, unique viewer credentials, `camera01` alias, camera-specific frames/timestamps, configured dimensions, and offline/reconnect behavior.
- The same integration test fetched an authenticated MediaMTX playlist and segment through the API proxy.
- ONVIF SOAP tests cover device information, capabilities, profiles, stream URI, authentication rejection, and PTZ capability boundaries.
- The `onvif-zeep` client library independently calls Device, Media, and PTZ operations over loopback HTTP. The `WSDiscovery` package parser independently parses actual UDP Probe response packets containing all 12 XAddrs.
- Docker Compose runtime and Docker multicast behavior are not verified because Docker is not installed on the current host.
