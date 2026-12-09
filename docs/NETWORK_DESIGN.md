# Network Design

## Current Compatibility Mode

Compose provides a default application bridge for the API, frontend, MediaMTX, publisher, and ONVIF service. Host ports are loopback-bound. The `10.10.x.x` addresses, MAC addresses, and VLAN numbers in the inventory and `config/network.json` are desired-state configuration only. They are not configured on interfaces, and Compose does not provide network namespaces, ARP identity, VLAN isolation, DHCP/DNS, routing, firewall enforcement, or Kali connectivity.

MediaMTX provides path identities (`cam-01/stream1` ... `cam-12/stream1`), not per-camera IP services. ONVIF XAddrs and compatibility RTSP URLs point to a host-published service. Docker Desktop multicast delivery is unverified.

## Target Full Linux Topology

Run only inside a dedicated disposable Ubuntu Linux VM/host. `config/network.json` records and validates the desired topology; its `.1` gateway addresses are proposed values and no host/network changes have been applied. The intended topology is:

```text
                         +-- VLAN 10 10.10.20.0/24 -- CAM-01..06
Kali namespace -- 10.10.50.0/24 -- router/firewall namespace -- VLAN 20 10.10.30.0/24 -- CAM-07..12
 management 10.10.10.0/24                  NVR 10.10.40.0/24
```

| Segment | CIDR | Gateway | Planned members |
|---|---|---|---|
| Management | `10.10.10.0/24` | `10.10.10.1` (proposed) | Management plane; endpoint addresses not assigned |
| VLAN 10 Camera A | `10.10.20.0/24` | `10.10.20.1` (proposed) | CAM-01..06 (`10.10.20.101`..`.106`) |
| VLAN 20 Camera B | `10.10.30.0/24` | `10.10.30.1` (proposed) | CAM-07..12 (`10.10.30.107`..`.112`) |
| NVR | `10.10.40.0/24` | `10.10.40.1` (proposed) | NVR endpoint address not assigned |
| Attacker (VLAN 30) | `10.10.50.0/24` | `10.10.50.1` (proposed) | Kali endpoint address not assigned |

The router/firewall is the only permitted inter-segment path. Policy intent (not yet implemented): inter-segment traffic is denied by default; lab-specific, authorized access is explicitly allowed; camera segments cannot initiate to Kali; NVR management is unavailable from Kali unless an active lab permits it; external egress and host-management access are denied by default.

## Planned Linux Provisioning Model

- Dedicated bridge and VLAN-aware bridge/device; one namespace and veth pair per camera, NVR, router/firewall, and Kali attachment.
- `config/network.json` is the desired topology contract; validation ensures non-overlapping IPv4 segments, valid proposed gateways/VLAN IDs, and camera IP/VLAN membership. It is not evidence of provisioned networking.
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

**ARP acceptance boundary:** Kali on VLAN 30 should resolve its gateway, not camera MACs on VLANs 10 and 20. Verify each camera MAC from an authorized same-VLAN observation point. Test permitted cross-VLAN access separately with routed traffic. Camera isolation also requires bridge-port filtering within each camera VLAN; a router firewall alone cannot enforce it.

**Disconnected prototype:** The Linux supervisor now starts a router-local dnsmasq with static-only MAC reservations and `range.test` records for the fifteen internal endpoints. It configures no upstream DNS resolver. Router input permits DNS and DHCP. Forwarding defaults to deny, with two exceptions for the internal endpoints: management → manifest camera IPs on TCP 8443 (HTTPS), and NVR → manifest camera IPs on TCP 8554 (interleaved RTSP). Source interface and source IP must match; only established replies are allowed back. No application flow is granted to Kali. These rules do not start the application listeners. Endpoints start with static addresses, so a successful preview does not prove that a client obtained a lease. The internal attacker endpoint is not an attached Kali VM; its synthetic MAC is not a reservation for an external NIC. DHCP exchange, DNS response, daemon cleanup and service availability still require live Ubuntu evidence.

**Optional endpoint workloads:** `--with-workloads` accompanies `--apply-disconnected` on the dedicated Ubuntu VM only. It requires an unprivileged `cctv-range` service account with read/execute access to the checkout and Python environment, backend and streaming Python dependencies, util-linux, OpenSSL, FFmpeg, MediaMTX 1.22.1 and a `RTSP_CREDENTIAL_MASTER` of at least 32 characters. Each camera gets its own authenticated RTSP paths, local publisher and HTTPS device route. The NVR records from manifest camera IPs; its API is loopback-only. TLS certificates are ephemeral and self-signed. Endpoint state, including recordings, is disposable; normal teardown removes it. Abrupt supervisor death can leave temporary directories that require operator cleanup. Namespace PID reporting is not a service readiness check. This mode has not passed live Ubuntu acceptance.
