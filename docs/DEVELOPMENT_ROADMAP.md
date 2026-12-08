# Development Roadmap

This roadmap distinguishes the current compatibility application/protocol stack from the owner's full Linux network-range goal. A checkbox means source implementation and a relevant test exist; it does not imply Compose or Linux-host validation unless explicitly stated.

## Phase 0 — Architecture and Contract Baseline

- [x] Audit existing source, tests, Compose, migrations, docs, and environment.
- [x] Document component planes, service boundaries, database/API contracts, network design, deployment modes, security boundaries, resource estimates, and dependencies.
- [x] Record current vs. missing behavior without claiming a full network range.

**Acceptance:** six requested planning docs exist; architecture diagrams and tables distinguish implemented, partial, not implemented, and environment-blocked behavior; test results cite executed commands.

## Phase 1 — Compatibility Foundation

- [x] FastAPI/SQLite inventory and Alembic startup migration.
- [x] Adopt previous unversioned `devices` tables without dropping data.
- [x] Responsive React dashboard, search/filter/layout, API polling, MJPEG development fallback.
- [x] Loopback-only Compose mappings and reset/backup scripts.

**Acceptance:** backend migration/API suite and frontend tests/build pass; no local user DB is used by pytest.

## Phase 2A — Protocol Compatibility (Current)

- [x] One canonical manifest drives 12 camera identities, stream settings, profiles, and PTZ support.
- [x] MediaMTX RTSP with one publisher/path per camera and unique derived publisher/viewer credentials.
- [x] Configurable pattern, resolution, FPS, per-camera source hue, and offline-camera selection.
- [x] Authenticated per-camera publisher start/stop through a private internal control listener; only fixed allowlisted actions are accepted.
- [x] Vulnerable anonymous RTSP is opt-in; secure auth is default.
- [x] RTSP control-plane status, API health/status separation, and browser HLS proxy from the same MediaMTX streams.
- [x] ONVIF Device/Media SOAP subset, WS-Discovery Probe/Resolve, UsernameToken digest/Basic auth, and selected PTZ simulation.
- [x] Native MediaMTX/FFmpeg integration, Zeep SOAP, and loopback WS-Discovery protocol tests.
- [ ] Docker Compose build/start and Docker multicast interoperability; blocked by missing Docker on the current host.

**Acceptance:** all 12 main RTSP paths decode in FFmpeg and Chromium; client reads authenticate per camera; stream settings and labeled/timestamped frames match the manifest; the `camera01`..`camera12` aliases are configured; one camera stops/restarts from the dashboard while 11 peers stay online; HLS proxy returns playlist/segment; an independent ONVIF client reads Device/Media/PTZ information; discovery replies contain device-specific XAddrs. Native tests pass; Docker-specific acceptance remains pending.

## Resource and Dependency Planning

These are sizing estimates, not benchmark results. Current Compose memory caps total about 3.6 GiB across eight services, including 1.5 GiB for the recorder. For 12 FFmpeg publishers, recorder readers/jobs, API/frontend, and Docker overhead, plan at least 8 vCPU/16 GiB RAM for integrated testing; profile before increasing stream settings. The current streams are 640x360@5 FPS except configured 800x450@6 FPS cameras. Per-camera encoders use one thread.

Full Linux range planning target: 8 vCPU, 16 GiB RAM, and a dedicated 1 Gb/s isolated virtual network. NVR disk sizing must be selected with retention: at an assumed average 1 Mb/s per camera, 12 cameras produce approximately `12 * 1 Mb/s * 86400 / 8 = 129.6 GB/day` before filesystem/container overhead. This is an estimate, not a measured bitrate; use observed segment sizes before setting production retention/quota.

Current dependencies: Docker Engine/Compose v2 for deployment; MediaMTX for RTSP/HLS; FFmpeg for camera source publishers; Python/FastAPI/SQLAlchemy/Alembic/PyYAML/defusedxml; React/Vite/hls.js; ONVIF SOAP uses `defusedxml`; development interoperability tests use `onvif-zeep` and `WSDiscovery`. Full network implementation additionally requires a dedicated Ubuntu Linux VM, iproute2, nftables, dnsmasq, and explicit capability/cleanup review.

## Planned Data Model

The database currently has only `devices`; stream/profile source configuration lives in `config/cameras.json` and passwords are derived from `.env`. Future models should be added through additive Alembic revisions with foreign keys/indexes:

| Entity | Planned relationships / purpose |
|---|---|
| `users`, `roles`, `user_roles`, `audit_logs` | Authenticated control-plane access and auditable administration |
| `camera_models`, `camera_profiles`, `devices` | Manufacturer/model/firmware and secure/vulnerable behavior profile |
| `networks`, `vlans`, `network_interfaces`, `device_services` | Persisted desired/observed topology and open service configuration |
| `streams`, `nvrs`, `recordings`, `motion_events` | Stream identity, NVR enrollment, actual recording metadata, retention and playback |
| `vulnerabilities`, `device_vulnerabilities` | Findings/evidence/remediation linked to affected devices and services |
| `labs`, `lab_instances`, `lab_progress`, `lab_results` | Reproducible exercises, scoring, state/reset, and learner progress |

Do not persist passwords as plaintext. Existing `devices` data must remain readable across revisions; tests must cover upgrade/adoption and reset behavior using temporary databases.

## Phase 2B — Compose and Device Service Validation

- [ ] Run Compose on a Docker-capable host and verify generated config volume, container health, service dependency/restart behavior, persistent DB, and credential generation.
- [ ] Verify RTSP with VLC/FFmpeg inside and outside Compose on loopback.
- [ ] Verify ONVIF with independent clients inside Compose; confirm multicast limitations and document platform-specific discovery behavior.
- [x] Add synthetic per-device HTTP/HTTPS management, profile behavior, service lifecycle, event notifications, and export/import with an explicit management credential policy.
- [ ] Decide whether each camera needs a separate process/container or whether path-isolated MediaMTX plus ONVIF endpoints is sufficient for the compatibility deployment.

## Phase 3 — Full Linux Network Plane

- [x] Record the requested management, camera, NVR, and attacker subnets in a desired-state manifest and validate camera IP/VLAN membership; this does not provision networking.
- [ ] Architecture review and explicit owner approval for host-level network provisioning.
- [ ] Dedicated Ubuntu VM implementation of namespaces, veth pairs, VLAN-aware bridge, gateways, DHCP/DNS, routing, and default-deny nftables.
- [ ] Controller supports typed allowlisted operations, desired-state inspection, rollback, ownership tags, and idempotent cleanup.
- [ ] Kali VM attachment and positive/negative connectivity tests.

**Acceptance:** verify namespace/interface/IP/MAC assignments from Linux tools, DHCP/DNS/ARP behavior, intended routing, VLAN/firewall isolation, denied egress, Kali reachability, and cleanup restoration. Database rows or Compose network membership are not acceptable substitutes.

## Phase 4 — NVR

- [x] Isolated recorder service with an independent FFmpeg process per active camera and persistent media/index volume.
- [x] Continuous, scheduled, and decoded-frame motion-triggered recording for configured RTSP paths.
- [x] Durable session index, startup recovery, retention deletion, storage quota enforcement, snapshots, playback/range proxy, search filters, and filesystem health.
- [x] Dashboard recording state, policy/schedule controls, timeline/date selection, playback, snapshot viewer, and storage usage.
- [x] Native MediaMTX/FFmpeg test records two simultaneous cameras, scales to all 12, decodes all outputs, and verifies schedule, motion, quota, retention, and restart recovery.
- [ ] Docker Compose build/start and named-volume/container resource validation; blocked by missing Docker on the development host.

**Acceptance:** native-process acceptance passes against generated RTSP sources. Docker container acceptance remains pending on a Docker-capable host; filesystem free-space reporting does not include physical SMART health.

## Phase 5 — CCTV Device Behavior Engine

- [x] Seven synthetic profiles: generic, ONVIF-compatible, legacy, secure, PTZ, misconfigured, and DVR/NVR.
- [x] Persistent independent per-device profile/settings/service state, salted management credential hashes, health, time sync, restart/disconnect, and service enable/disable.
- [x] Real HTTP and HTTPS management protocol endpoints with profile-specific authentication and synthetic service banners; no proprietary firmware compatibility claims.
- [x] Configuration export/import and bounded persistent event log/SSE notifications.
- [x] Independent HTTP/HTTPS client tests cover every profile, auth isolation, configuration persistence, service/network lifecycle, and profile service gating.
- [ ] Dedicated namespaces/addresses per device; this remains a Phase 3 network-plane prerequisite and is not represented by path-based HTTP service identities.
- [ ] Docker Compose listener/certificate/volume validation; blocked by missing Docker on the development host.

**Acceptance:** profile and service behavior passes native HTTP/HTTPS/ONVIF client tests. Device HTTP paths are per-device but share emulator listeners/IPs; only the Linux network plane can provide independent L2/L3 addresses.

## Phase 6 — Security Scenarios and Vulnerability Findings

- [x] Catalog nine synthetic scenarios with unique IDs, severity, affected profiles, preconditions, actual behavior, evidence criteria, expected outcomes, remediation, and reset steps.
- [x] Scenario activation requires explicit runtime enablement, exact loopback-lab acknowledgement, lab ID, a trusted dashboard origin, and one configured device.
- [x] Implement per-device default/weak management credentials, dynamic anonymous RTSP authorization, insecure HTTP, unnecessary service exposure, information disclosure, weak config writes, and insecure NVR config behaviors.
- [x] Verification performs fixed independent HTTP/ONVIF/FFmpeg probes; findings are created only from observed behavior and reset resolves them.
- [x] Vulnerability tests verify both active and reset/remediated behavior, including anonymous RTSP frame decoding and cross-camera denial.
- [ ] Incorrect VLAN segmentation scenario remains blocked until Phase 3 supplies actual Linux VLAN/network isolation; it is never represented by metadata as a finding.
- [ ] Docker deployment, loopback publication, and scenario volume boundaries; blocked by missing Docker on the development host.

**Acceptance:** runtime-capable scenarios require explicit loopback lab activation, are scoped to one device, and produce a finding only after a successful protocol verifier. Reset stops the actual vulnerable behavior and resolves its finding. VLAN/network scenarios remain pending the real Phase 3 network plane.

## Phase 7 — Labs and Operations

- [ ] Lab/session/scoring schema and reproducible definitions.
- [ ] Per-lab isolated target setup, Kali connectivity, evidence validation, hints, score, reset, and audit events.
- [ ] Backup/restore, cleanup, user auth, audit policy, and resource quotas.

**Acceptance:** learner completes tasks using real tools from the isolated Kali segment; result is validated from service/network evidence; reset restores the starting state.
