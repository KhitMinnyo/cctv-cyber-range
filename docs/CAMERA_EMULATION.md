# Camera Emulation

## Current implementation

The current inventory has 12 records with distinct IDs, IP metadata, MAC metadata, locations, and secure/vulnerable profile labels. These are database records and are not bound to independent interfaces or camera services. The HTTP API provides inventory/detail endpoints and a per-record generated MJPEG feed. That feed is a synthetic scene, not real camera footage.

## Not implemented

Independent HTTP/HTTPS camera management services, per-model service behavior, login/configuration endpoints, RTSP, ONVIF, and live device management are not implemented. Profile labels do not enable or weaken authentication because there are no camera protocol endpoints yet.

## Verification

Backend tests verify the inventory uniqueness constraints and generated JPEG bytes. They do not claim independent service identity or camera protocol interoperability.
