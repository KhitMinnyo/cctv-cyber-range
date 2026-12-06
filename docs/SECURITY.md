# Security Notes

- Compose ports bind to loopback by default; do not change to public bindings for an untrusted network.
- The current platform is not an isolation boundary and does not implement network egress controls.
- Camera addresses and MAC addresses are illustrative inventory identities, not configured host interfaces.
- RTSP intentionally varies by profile: vulnerable paths allow anonymous viewing, secure paths require credentials. These generated streams are only for the isolated range and host ports bind to loopback.
- Default RTSP credentials are lab-only. Set private values in `.env` and do not expose RTSP to untrusted networks.
- There is no user authentication or authorization yet.
- Vite development and preview servers bind to loopback; Compose host ports also bind to loopback.
- `scripts/reset.sh` removes the persistent Compose volume only after an exact `RESET` confirmation. Back up first if data matters.
- The current generated MJPEG feed is synthetic and contains no external camera data.
- Do not run future network provisioning against a production host. Use a disposable, dedicated Linux VM and obtain explicit operator approval before privileged host networking changes.
