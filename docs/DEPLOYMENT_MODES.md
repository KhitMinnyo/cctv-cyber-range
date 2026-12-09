# Deployment Modes

## Mode A — macOS/Docker Desktop Compatibility

Purpose: develop and operate the dashboard, SQLite-backed control API, MediaMTX/FFmpeg RTSP/HLS compatibility streams, ONVIF SOAP/WS-Discovery, NVR, and synthetic HTTP/HTTPS device behaviors without claiming L2/L3 camera emulation.

Published host listeners are bound to loopback:

| Service | Host endpoint |
|---|---|
| Dashboard | `http://127.0.0.1:8080` |
| API | `http://127.0.0.1:8000` |
| RTSP TCP | `127.0.0.1:8554` |
| HLS diagnostic endpoint | `http://127.0.0.1:8888` (dashboard uses API proxy) |
| ONVIF SOAP | `http://127.0.0.1:8081` |
| Device HTTP | `http://127.0.0.1:8092/devices/{device_id}` |
| Device HTTPS | `https://127.0.0.1:8445/devices/{device_id}` (self-signed local certificate) |
| WS-Discovery UDP | `127.0.0.1:3702` port publication; multicast forwarding is platform-dependent and unverified |

This mode has one Compose bridge. Device HTTP/HTTPS routes are distinct by device path and persistent behavior profile but share emulator listener IPs. It does not provision per-camera IP/MAC interfaces, VLANs, ARP, routing, firewall rules, DHCP/DNS, Kali access, or network egress controls. Camera address fields are inventory metadata. Do not use this as a public-facing service or a security boundary.

## Mode B — Full Ubuntu Linux Range (Not Implemented)

Target: a dedicated native Ubuntu Linux VM/host with Docker Engine and a separately reviewed privileged network controller. Planned network services include namespaces, veth pairs, bridge/VLAN configuration, DHCP/DNS, routing, nftables, and an authorized Kali attachment. Implementation must be isolated from production networks, deny egress by default, and provide reversible cleanup.

No full Linux range Compose profile or network setup script exists yet. The current Mac host lacks native iproute2, nftables, and native Linux namespaces. No host network changes were made. Mode B requires explicit operator approval before any privileged interface/firewall operation.

## Mode Selection and Verification

`scripts/install.sh` detects OS and missing Docker prerequisites. It currently builds compatibility services; it does not silently provision or pretend to provision Linux networking. Use `docs/TESTING.md` to distinguish native RTSP/ONVIF protocol tests from Docker and Linux network tests. For Docker Desktop build/start, playback and persistence results, see the [Compose deployment review](COMPOSE_REVIEW.md).

## Phase 1 Linux network boundary

VLAN 30 is reserved for the isolated attacker attachment in full Linux mode. Do not attach it to the VM management NIC or a physical LAN. Docker Desktop mode does not provision this attachment.
