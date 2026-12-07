# Camera Emulation

## Current implementation

`config/cameras.json` is the source for the 12 camera seed records, IP/MAC metadata, profile, stream path, resolution/FPS/source settings, and PTZ capability. IP/MAC values are not bound to independent interfaces. Compose runs one FFmpeg publisher per camera into a distinct MediaMTX path (`cam-01/stream1` through `cam-12/stream1`) and a `camera01/stream1` compatibility alias. Generated scenes contain hallway geometry, moving subjects, camera/location labels, and live timestamps. A shared credential master derives unique publisher/viewer identities per camera and purpose.

## Not implemented

Independent HTTP/HTTPS camera management services, per-model login/configuration endpoints, and per-camera IP services are not implemented. ONVIF is a separate protocol service with per-camera device information and Media profiles. Anonymous RTSP reads are disabled by default; setting `ENABLE_VULNERABLE_RTSP=true` explicitly enables anonymous reads only for vulnerable-profile paths. This is an isolated stream scenario, not a complete firmware emulator.

## Verification

Backend tests verify inventory uniqueness and generated MJPEG bytes. An optional MediaMTX/FFmpeg integration test verified all 12 RTSP paths, frame playback, and profile authentication. It does not verify per-camera IP identities or independent physical-device behavior.
