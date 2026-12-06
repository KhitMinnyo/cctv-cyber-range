# RTSP and ONVIF

## RTSP status

Implemented for Compose compatibility mode. MediaMTX serves TCP RTSP on loopback port 8554 and the FFmpeg publisher generates 12 distinct H.264 test-pattern streams:

```text
rtsp://localhost:8554/cam-01/stream1
...
rtsp://localhost:8554/cam-12/stream1
```

CAM-01/02/04-07/09/10/12 permit anonymous reads as vulnerable-profile scenarios. CAM-03/08/11 require username `secure-viewer` and the password from `RTSP_SECURE_PASSWORD` (Compose default: `range-secure-lab`). Publisher credentials come from `RTSP_PUBLISH_PASSWORD`. Set private values in `.env`; do not expose these lab services publicly. The host URL is a Compose compatibility endpoint and does not represent camera-IP interfaces.

The API reports `rtsp_url`, `rtsp_requires_auth`, and `rtsp_status` from the internal MediaMTX Control API. Browser playback remains MJPEG.

Read a vulnerable-profile camera anonymously with FFmpeg:

```sh
ffmpeg -rtsp_transport tcp -i rtsp://localhost:8554/cam-01/stream1 -frames:v 1 frame.jpg
```

Read secure-profile CAM-03 with the configured lab credentials:

```sh
ffmpeg -rtsp_transport tcp -i rtsp://secure-viewer:range-secure-lab@localhost:8554/cam-03/stream1 -frames:v 1 frame.jpg
```

VLC accepts the same RTSP URLs. Change the secure password in `.env` if using a non-default local value.

## ONVIF status

Not implemented. There is no WS-Discovery responder, ONVIF Device/Media service, PTZ interface, or ONVIF authentication.

## Verification requirements for a future implementation

- RTSP verified on this host with MediaMTX v1.22.1 and FFmpeg: all 12 paths became ready; FFmpeg read a frame from a vulnerable path; anonymous access to a secure path was rejected; authenticated playback succeeded.
- Repeat with VLC/FFmpeg against the Compose service after startup.
- Confirm WS-Discovery and GetDeviceInformation using an independent ONVIF client on the isolated lab segment.
- Per-camera IP connectivity still requires the future isolated Linux network implementation.

No interoperability claim should be made until those tests run against the actual services.
