# Network Design

## Current Compatibility Mode

Compose provides a default application bridge for the API, frontend, MediaMTX, publisher, and ONVIF service. Host ports are loopback-bound. `192.168.x.x`, MAC addresses, and VLAN numbers in the camera inventory are **metadata only**. They are not configured on interfaces, and Compose does not provide network namespaces, ARP identity, VLAN isolation, DHCP/DNS, routing, firewall enforcement, or Kali connectivity.

MediaMTX provides path identities (`cam-01/stream1` ... `cam-12/stream1`), not per-camera IP services. ONVIF XAddrs and compatibility RTSP URLs point to a host-published service. Docker Desktop multicast delivery is unverified.

## Target Full Linux Topology

Run only inside a dedicated disposable Ubuntu Linux VM/host. The intended topology is:

```text
                         +-- VLAN 10 192.168.10.0/24 -- CAM-01..08
Kali namespace -- VLAN30+-- router/firewall namespace -- VLAN 20 192.168.20.0/24 -- CAM-09..12 + NVR
192.168.30.50             gateways: .30.1 / .10.1 / .20.1
```

| Segment | CIDR | Gateway | Planned members |
|---|---|---|---|
| VLAN 10 Camera A | `192.168.10.0/24` | `192.168.10.1` | CAM-01..08 (`192.168.10.101`..`.108`) |
| VLAN 20 Camera B/NVR | `192.168.20.0/24` | `192.168.20.1` | CAM-09..12 (`192.168.20.109`..`.112`), NVR `192.168.20.200` |
| VLAN 30 Attacker | `192.168.30.0/24` | `192.168.30.1` | Kali `192.168.30.50` |

The router/firewall is the only permitted inter-VLAN path. Example policy intent (not yet implemented): Kali may discover/scan camera services for authorized labs; camera VLANs cannot initiate to Kali; NVR may reach enrolled RTSP/ONVIF endpoints; NVR management is not reachable from Kali unless the active lab permits it; all external egress and host-management access are denied by default.

## Planned Linux Provisioning Model

- Dedicated bridge and VLAN-aware bridge/device; one namespace and veth pair per camera, NVR, router/firewall, and Kali attachment.
- Assign configured MAC/IP inside the namespaces; namespace-local routes and gateways.
- dnsmasq or equivalent for DHCP reservations and local DNS; static reservations for the default inventory.
- nftables rules applied in the router/firewall namespace, not by arbitrary API commands.
- Controller records every created link/namespace/rule so reset and cleanup can remove only resources it owns.
- Kali attaches as a separate authorized VM interface to VLAN 30; it is never implicitly connected to production or the host management network.

## Host Isolation Requirements

1. Use an isolated Ubuntu VM with a dedicated virtual NIC/network segment and snapshots.
2. Do not bridge the lab to a production LAN. Default-deny host forwarding and VM egress.
3. No service receives `/var/run/docker.sock`; the API has no `CAP_NET_ADMIN`.
4. A dedicated controller receives only the minimum Linux networking capabilities and operates on a unique, namespaced resource prefix.
5. Preview/approve topology changes, expose an explicit teardown plan, and retain cleanup state. No host network changes are performed by the current project.

## Mode Acceptance Tests (Future)

- Each configured device appears in its own namespace with the configured IP/MAC; `ip -n`, `ip link`, and ARP checks agree with the manifest.
- Kali obtains its reserved lease/DNS record and can only reach the intended VLAN/services.
- nftables blocks forbidden VLAN paths and external egress; positive and negative packet tests run.
- Stop/reset removes only range-owned namespaces, veths, bridge/VLAN interfaces, routes, and nftables table, and restores the pre-test host state.
- These tests require explicit approval and a disposable Linux VM. They must never be substituted with database metadata checks.
