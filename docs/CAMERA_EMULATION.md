# Camera Emulation

## Current implementation

`config/cameras.json` is the source for the 12 camera seed records, IP/MAC metadata, profile, stream path, resolution/FPS/source settings, and PTZ capability. IP/MAC values are not bound to independent interfaces. Compose runs one FFmpeg publisher per camera into a distinct MediaMTX path (`cam-01/stream1` through `cam-12/stream1`) and a `camera01/stream1` compatibility alias. Generated scenes contain hallway geometry, moving subjects, camera/location labels, and live timestamps. A shared credential master derives unique publisher/viewer identities per camera and purpose.

## Synthetic Device Behavior

Seven synthetic profiles provide independent persisted settings/service state and actual HTTP/HTTPS management paths, authentication, firmware metadata, time synchronization, restart/disconnect, service enable/disable, event notifications, and configuration import/export. ONVIF remains a separate protocol service; per-device enabled state now gates its operations. Security weaknesses require explicit per-device Phase 6 scenario activation. Anonymous RTSP is dynamically authorized for one path by MediaMTX's external-auth callback; there is no global anonymous-read flag.

Device paths share HTTP/HTTPS emulator listener IPs. The profile engine does not create independent camera interfaces; actual per-device IPs/VLANs require Phase 3's Linux network plane. The implementation is synthetic and does not claim proprietary firmware compatibility.

## Verification

Backend tests verify inventory uniqueness and generated MJPEG bytes. Native independent HTTP/HTTPS, ONVIF, FFmpeg RTSP, and NVR clients verify the implemented per-device protocol behaviors. They do not verify separate L2/IP identities or native Linux VLAN behavior.
