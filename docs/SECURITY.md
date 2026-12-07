# Security Notes

- Compose ports bind to loopback by default; do not change to public bindings for an untrusted network.
- The current platform is not an isolation boundary and does not implement network egress controls.
- Camera addresses and MAC addresses are illustrative inventory identities, not configured host interfaces.
- RTSP requires unique per-camera credentials by default. Anonymous reads for vulnerable-profile paths are enabled only with explicit `ENABLE_VULNERABLE_RTSP=true` opt-in; all streams are generated lab sources and host ports bind to loopback.
- A random 64-hex `RTSP_CREDENTIAL_MASTER` is generated in mode-600 `.env` by the installer. Per-camera publisher/viewer credentials are HMAC-derived and not stored in SQLite.
- The camera HLS endpoint proxies authenticated MediaMTX content and injects per-camera credentials server-side. The API is unauthenticated; loopback-only binding is mandatory until user authentication is implemented.
- Anonymous RTSP is disabled by default and only enabled with explicit `ENABLE_VULNERABLE_RTSP=true` opt-in.
- ONVIF WS-Discovery is unauthenticated by design. SOAP endpoints require per-camera WS-Security UsernameToken digest or HTTP Basic credentials.
- There is no user authentication or authorization yet.
- Vite development and preview servers bind to loopback; Compose host ports also bind to loopback.
- `scripts/reset.sh` removes the persistent Compose volume only after an exact `RESET` confirmation. Back up first if data matters.
- The current generated MJPEG feed is synthetic and contains no external camera data.
- Do not run future network provisioning against a production host. Use a disposable, dedicated Linux VM and obtain explicit operator approval before privileged host networking changes.
