# Installation

## Docker Compose

Run `./scripts/install.sh`, then `./scripts/start.sh`. The installer checks Docker/Compose, generates a random camera credential master in `.env` if needed, and identifies macOS compatibility mode. Dashboard/API/RTSP/HLS/ONVIF and synthetic device HTTP/HTTPS ports bind to loopback. Alembic upgrades run automatically. Use `scripts/show-camera-credentials.py CAM-03` and `scripts/show-device-credentials.py CAM-03` to display initial local viewer/management credentials. Security scenarios are disabled unless `ENABLE_SECURITY_SCENARIOS=true`, `SCENARIO_LAB_ISOLATION_ACK=ISOLATED_LOOPBACK_LAB`, and a `SCENARIO_LAB_ID` are explicitly set; activate scenarios per device in the dashboard. `./scripts/health-check.sh`, `./scripts/stop.sh`, and `./scripts/backup.sh` are available. `./scripts/reset.sh` asks for exact `RESET` confirmation before removing persistent state and NVR media volumes.

## Local development

Requires Python 3.10+ recommended and Node.js 20+. From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
make dev-api
```

In another terminal install frontend packages from `frontend/` and run `npm run dev`. The development UI is served on loopback port 5173 and proxies the API to loopback port 8000. Set `RTSP_CREDENTIAL_MASTER` and `CAMERA_CONFIG_DIR` before starting MediaMTX/publisher/ONVIF development processes; keep `ONVIF_DISCOVERY_ENABLED=false` unless explicitly running the loopback discovery test. Run `npm test` and `npm run build` in `frontend/` to verify the UI.

## Full Linux networking

Not available yet. A future full network deployment must use a dedicated native Ubuntu host/VM and validate namespace, bridge, VLAN, iproute2, nftables, and isolation prerequisites. Compose RTSP paths do not provision per-camera IP interfaces. Do not treat inventory addresses as real L2/L3 emulation.
