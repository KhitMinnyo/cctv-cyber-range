# Network Design

## Current mode

The current compatibility mode is application-level only. Device IP, MAC, and VLAN values are inventory metadata; they are not assigned to OS interfaces. There are no namespaces, bridges, DHCP/DNS, ARP, routes, or firewall-managed segments in Phase 1.

## Target topology

| Segment | CIDR | Gateway | Planned use |
|---|---|---|---|
| VLAN 10 | 192.168.10.0/24 | 192.168.10.1 | Cameras CAM-01 through CAM-08 |
| VLAN 20 | 192.168.20.0/24 | 192.168.20.1 | Cameras CAM-09 through CAM-12 and NVR |
| VLAN 30 | 192.168.30.0/24 | 192.168.30.1 | Kali/operator workstation |

Implement only on a dedicated Linux host/VM with explicit isolation and egress denied by default. Docker Desktop on macOS cannot provide equivalent host namespace and layer-2 behavior. No privileged host networking was attempted.
