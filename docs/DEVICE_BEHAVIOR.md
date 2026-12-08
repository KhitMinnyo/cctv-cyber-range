# Synthetic Device Behavior

## Scope

The device behavior service implements seven named profiles from `config/device_profiles.json`: Generic IP Camera, ONVIF-compatible Camera, Legacy IP Camera, Secure IP Camera, PTZ Camera, Misconfigured Camera, and DVR/NVR Device. The manifest maps CAM-01 through CAM-12 and the virtual recorder `NVR-01` to profiles. All manufacturers, model identifiers, firmware strings, banners, and serials are synthetic; no proprietary firmware compatibility is claimed.

Each device has its own persistent row in `device-behavior.sqlite3`, including profile, settings, enabled services, connectivity/restart state, management username, salted password hash, and update time. A bounded event journal persists configuration, credentials, time, service, network, and restart changes. The database is on the existing persistent `range-data` volume and shared read/write by the API, ONVIF process, and device service.

## Network And Listeners

- HTTP management listener: `http://localhost:8092/devices/{device_id}`.
- HTTPS management listener: `https://localhost:8445/devices/{device_id}` using a generated self-signed certificate for `localhost`/`127.0.0.1`.
- Both host ports are loopback-bound in Compose. Device instances have distinct protocol paths and independent config/service/auth state, but currently share the emulator's listener/IP. Per-camera L2 addresses, VLAN attachment, and actual NIC isolation still depend on the unimplemented Phase 3 Linux network plane.
- `NVR-01` is a synthetic device behavior identity associated with the real Phase 4 recorder service; it is not an additional camera row.

## Profile Behavior

| Profile | Management transport | Other behavior |
|---|---|---|
| Generic IP Camera | HTTP and HTTPS | Basic-auth management, RTSP and ONVIF services |
| ONVIF-compatible Camera | HTTP and HTTPS | Device metadata and ONVIF service identity |
| Legacy IP Camera | HTTP only | HTTPS is disabled; service response remains synthetic |
| Secure IP Camera | HTTPS only | HTTP is disabled; Basic auth required |
| PTZ Camera | HTTP and HTTPS | Advertises PTZ and exposes the existing simulated ONVIF PTZ operations |
| Misconfigured Camera | HTTP only | Intentionally weaker service posture; unauthenticated data/config access is still disabled unless a Phase 6 scenario is activated |
| DVR/NVR Device | HTTP and HTTPS | Recorder-device identity; actual recording is provided by the separate Phase 4 NVR |

Every device endpoint reports a synthetic service banner and device/firmware metadata. `/device/config`, `/device/time`, `/services`, `/health`, `/device/restart`, `/events`, and `/events/stream` provide protocol responses. Settings include hostname, display name, manufacturer/model/firmware metadata, location, timezone, NTP host, and daylight-saving flag. Time sync accepts timezone-aware timestamps and is bounded to one year of offset. Events are available as a persistent JSON journal and authenticated Server-Sent Events.

Management credentials are unique per device and derived from `RTSP_CREDENTIAL_MASTER` initially. Stored credentials use salted PBKDF2 hashes; configuration export never contains passwords or hashes. `scripts/show-device-credentials.py CAM-01` (or `NVR-01`) displays the initial derived management credential; it cannot recover a credential after it has been changed. The credential-change API rotates the management credential only. RTSP publisher/viewer credentials and ONVIF viewer authentication remain separate per-camera identities and are not rotated by that endpoint.

## Control API

The local FastAPI control plane provides:

- `GET /api/devices` and `GET /api/devices/{id}` for profile, status, configuration, services, and management URLs.
- `PUT /api/devices/{id}/config`, `/profile`, `/services`, and `/credentials` for persisted per-device changes.
- `POST /api/devices/{id}/restart`, `/network/disconnect`, and `/network/connect` for lifecycle controls. Camera disconnect/service changes also stop/start that camera's publisher; they do not remove a host interface.
- `GET /api/devices/{id}/events` for persisted device events.
- `GET /api/devices/export` and `POST /api/devices/import` for versioned configuration transfer. Import requires all known device IDs exactly once, rejects unsupported service/profile combinations, is validated before commit, and excludes credentials.

Write endpoints require a trusted local dashboard Origin. The existing API has no user authentication; local processes that can access the loopback control plane are trusted. The HTTPS certificate is self-signed and intended for local training clients.

## Verification And Boundaries

Native independent HTTP and HTTPS clients verify secure/legacy transport behavior, Basic auth isolation, default-off misconfiguration, service banners, profile-specific data, lifecycle availability, events, and the DVR/NVR identity. Store/API tests verify profile coverage, persistence, import validation, service/credential isolation, and RTSP publisher lifecycle hooks. Phase 6 scenarios separately verify anonymous disclosure while active and denial after reset. ONVIF tests verify per-device service availability and the existing independent Zeep client.

The emulator gives distinct device identities and service behavior, but does not create separate network namespaces or IP interfaces. “Network disconnect” denies the device protocol endpoints and stops the camera's RTSP publisher. Actual L2/L3 disconnection requires Phase 3. Device credentials, banners, and behavior are synthetic training values; no proprietary firmware or vendor-specific management protocol compatibility is claimed.
