# Security Notes

- Compose ports bind to loopback by default; do not change to public bindings for an untrusted network.
- The current platform is not an isolation boundary and does not implement network egress controls.
- Camera addresses and MAC addresses are illustrative inventory identities, not configured host interfaces.
- Vulnerable/secure labels are metadata only; no real vulnerable camera services are exposed.
- There is no user authentication or authorization yet.
- Vite development and preview servers bind to loopback; Compose host ports also bind to loopback.
- `scripts/reset.sh` removes the persistent Compose volume only after an exact `RESET` confirmation. Back up first if data matters.
- The current generated MJPEG feed is synthetic and contains no external camera data.
- Do not run future network provisioning against a production host. Use a disposable, dedicated Linux VM and obtain explicit operator approval before privileged host networking changes.
