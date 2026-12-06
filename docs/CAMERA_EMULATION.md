# Camera Emulation

## Current implementation

The current inventory has 12 records with distinct IDs, IP metadata, MAC metadata, locations, and secure/vulnerable profile labels. IP/MAC values are not bound to independent interfaces. The HTTP API provides inventory/detail endpoints and generated per-record MJPEG feeds. Compose also runs one FFmpeg publisher per camera into a distinct MediaMTX path (`cam-01/stream1` through `cam-12/stream1`) using generated H.264 test patterns.

## Not implemented

Independent HTTP/HTTPS camera management services, per-model service behavior, login/configuration endpoints, ONVIF, and live device management are not implemented. RTSP does apply the profile distinction: vulnerable-profile paths permit anonymous reads, while secure-profile paths require the configured `secure-viewer` credential. This is an isolated stream scenario, not a complete firmware emulator.

## Verification

Backend tests verify inventory uniqueness and generated MJPEG bytes. An optional MediaMTX/FFmpeg integration test verified all 12 RTSP paths, frame playback, and profile authentication. It does not verify per-camera IP identities or independent physical-device behavior.
