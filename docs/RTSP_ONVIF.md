# RTSP and ONVIF

## Status

Not implemented. The browser feed is synthetic multipart MJPEG served by FastAPI. There is no MediaMTX service, RTSP endpoint, FFmpeg publisher, WS-Discovery responder, ONVIF Device/Media service, or PTZ implementation.

## Verification requirements for a future implementation

- Confirm RTSP DESCRIBE/SETUP/PLAY with an independent RTSP client such as FFmpeg or VLC against each configured stream path.
- Confirm WS-Discovery and GetDeviceInformation using an independent ONVIF client on the isolated lab segment.
- Verify authentication behavior and stream URI reachability for every profile.

No interoperability claim should be made until those tests run against the actual services.
