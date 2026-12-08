# Security Model

## Security Objectives

- Keep intentionally vulnerable services inaccessible from public and production networks.
- Preserve an explicit boundary between dashboard/control plane, media plane, ONVIF, and any future privileged network controller.
- Make service readiness and failure visible; never report metadata as network enforcement.
- Make resets scoped, confirmed, reversible from backup where data is persistent, and auditable.

## Trust Boundaries

| Boundary | Current control | Remaining gap |
|---|---|---|
| Host -> published application ports | Compose binds web/API/RTSP/HLS/ONVIF/device HTTP/HTTPS to loopback | Docker runtime unverified; local API has no user authentication |
| Browser -> HLS/media | HLS path is proxied through API; API derives viewer auth server-side | API is unauthenticated; loopback-only binding is mandatory |
| Publisher -> MediaMTX | Unique per-camera publisher credentials and path ACLs | RTSP is not encrypted; local bridge/host exposure is limited by compatibility deployment only |
| API -> publisher lifecycle control | HMAC-derived bearer token, internal Compose listener, per-camera start/stop allowlist, trusted dashboard-Origin check | Main API has no user auth; any local host process can use the loopback API |
| Viewer -> RTSP/ONVIF | Unique per-camera viewer identities; WS-Security digest or Basic accepted by ONVIF | Basic/RTSP/ONVIF use HTTP/TCP without TLS; intended only for isolated training use |
| Device management -> synthetic endpoints | Per-device Basic credentials are PBKDF2-hashed; HTTPS uses a generated self-signed local certificate; anonymous access is read-only for the explicit misconfigured profile | HTTP/HTTPS device paths share emulator listeners/IP; management credential rotation does not rotate RTSP/ONVIF credentials |
| Vulnerability scenarios -> synthetic devices | Scenarios default disabled; activation requires `ENABLE_SECURITY_SCENARIOS=true`, exact loopback isolation acknowledgement, lab ID, and per-device activation | No user accounts/authorization; any local process can call loopback API. VLAN scenarios are blocked until real network emulation exists |
| Control API -> Linux networking | Main FastAPI has no Docker socket, no `CAP_NET_ADMIN`, and no arbitrary command API | Network controller is not implemented |
| Lab -> host/Internet | No host network configuration is changed by current software | No actual egress/host firewall isolation exists in compatibility mode |

## Credentials and Secrets

- Installer creates a random 64-hex-character `RTSP_CREDENTIAL_MASTER` in ignored `.env` with mode 0600.
- Camera publisher, viewer, and MediaMTX control credentials are HMAC-derived per camera/purpose; they are not stored in SQLite or committed config.
- Device-management passwords are HMAC-derived per device initially and stored as salted PBKDF2 hashes after seed/rotation. Configuration export excludes all credentials. `scripts/show-device-credentials.py` reveals only the initial derived value and cannot recover a rotated password.
- `scripts/show-camera-credentials.py CAM-xx` prints viewer credentials to the local terminal. Treat terminal history/log capture as sensitive.
- The API uses HLS Basic credentials internally and proxies manifests/segments. No API response includes the HLS Authorization header.
- Vulnerabilities are not active by default. Scenario activation is explicit and per device; MediaMTX external auth permits anonymous RTSP only while the corresponding scenario is active. Do not enable scenarios on a deployment exposed beyond the private loopback lab.
- ONVIF discovery is unauthenticated by protocol design; ONVIF SOAP device operations require camera credentials.
- Device profile identities and firmware/banner strings are synthetic. No profile exposes anonymous data by default; the Misconfigured profile's anonymous disclosure exists only while the corresponding explicitly activated scenario is running. Configuration writes are separately scoped by scenario and reset on deactivation.

## Deployment Boundaries

### Compatibility Mode

Loopback bindings reduce accidental LAN exposure but are not user authentication, egress filtering, VLAN isolation, or a sandbox. Do not bind these services to `0.0.0.0` or publish them through a reverse proxy. Device service URLs are per-device paths on shared listeners, not independent IP interfaces. The configured camera IP/MAC/VLAN values are metadata only.

### Full Linux Range (Future)

- Dedicated, disposable Ubuntu VM; no production host.
- Network controller runs separately with only required capabilities and an allowlisted declarative API. Never mount the Docker socket into FastAPI.
- Deny external egress and host management access by default. Route only explicitly authorized lab flows.
- Record each created resource and its owner. Require preview/approval before applying host-level changes; cleanup only resources owned by this range.
- Vulnerable services attach only to lab segments. Dashboard/control plane is on a separate management path.

## Reset and Data Handling

`scripts/reset.sh` requires exact `RESET` confirmation and removes only this Compose project's named volumes/containers. Back up SQLite first. It does not remove `.env`, change host interfaces, or flush host firewall rules. Full Linux-network cleanup is not implemented and must not be approximated by a broad host cleanup command.
