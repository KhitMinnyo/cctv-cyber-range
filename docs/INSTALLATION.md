# Installation

## Docker Compose

Run `./scripts/install.sh`, then `./scripts/start.sh`. The installer checks Docker/Compose, generates a random camera credential master in `.env` if needed, and identifies macOS compatibility mode. Dashboard/API/RTSP/HLS/ONVIF and synthetic device HTTP/HTTPS ports bind to loopback. Alembic upgrades run automatically. Use `scripts/show-camera-credentials.py CAM-03` and `scripts/show-device-credentials.py CAM-03` to display initial local viewer/management credentials. Security scenarios are disabled unless `ENABLE_SECURITY_SCENARIOS=true`, `SCENARIO_LAB_ISOLATION_ACK=ISOLATED_LOOPBACK_LAB`, and a `SCENARIO_LAB_ID` are explicitly set; activate scenarios per device in the dashboard. `./scripts/health-check.sh`, `./scripts/stop.sh`, and `./scripts/backup.sh` are available. `./scripts/reset.sh` asks for exact `RESET` confirmation before removing persistent state and NVR media volumes.

## Docker Desktop is running but the CLI is missing (macOS)

Docker Desktop's application and the `docker` terminal command are separate. If the installer reports that the CLI is missing, it has not yet checked whether the engine is running. The installer and startup script automatically search `~/.docker/bin`, `/Applications/Docker.app/Contents/Resources/bin`, and `~/Applications/Docker.app/Contents/Resources/bin` when `docker` is absent from `PATH`. This changes only the script's environment.

If discovery still fails, open Docker Desktop → Settings → Advanced and enable Docker CLI tools installation (the wording can vary by version), then open a new terminal. For CLI tools installed in the user directory, you can also run:

```sh
export PATH="$HOME/.docker/bin:$PATH"
docker --version
docker compose version
docker info
./scripts/install.sh
./scripts/start.sh
```

If the CLI works but `docker info` fails, wait for Docker Desktop's engine to finish starting. Inspect `docker context show` and `docker context ls`, and check whether `DOCKER_HOST` or `DOCKER_CONTEXT` points to a different engine. The scripts preserve your selected context and do not change it automatically.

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

## Verification with system Python

Prefer the development virtual environment: `.venv/bin/python -m pytest` from the repository root. If an external verifier requires `python3 -m pytest` with a different interpreter, install dependencies locally for that interpreter first:

```sh
python3 scripts/install-test-deps.py
python3 -m pytest
```

The helper also restores the WSDL and schema files bundled with the installed `onvif-zeep` version, because some macOS `pip --target` installations omit those data files. The independent ONVIF client test requires them. Pytest includes `.test-deps` in its import path, and the test setup passes that path to integration service subprocesses. This directory is ignored by Git and does not install packages into global Python. Recreate it when changing Python versions or platforms. Avoid keeping it when testing a virtual environment with different dependency versions, since the local directory takes precedence.
