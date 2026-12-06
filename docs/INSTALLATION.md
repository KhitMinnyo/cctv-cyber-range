# Installation

## Docker Compose

Run `./scripts/install.sh`, then `./scripts/start.sh`. The installer checks Docker/Compose and identifies macOS compatibility mode. The dashboard binds to loopback at port 8080, the API at port 8000, and RTSP at port 8554. Alembic upgrades run automatically at API startup. Set RTSP credentials in `.env` before start. Use `./scripts/health-check.sh`, `./scripts/stop.sh`, or `./scripts/backup.sh` as needed. `./scripts/reset.sh` asks for the exact word `RESET`, then removes Compose containers and the persistent database volume; this is destructive and cannot be undone without a backup.

## Local development

Requires Python 3.10+ recommended and Node.js 20+. From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
make dev-api
```

In another terminal install frontend packages from `frontend/` and run `npm run dev`. The development UI is served on loopback port 5173 and proxies the API to loopback port 8000. Run `npm test` and `npm run build` in `frontend/` to verify the UI.

## Full Linux networking

Not available yet. A future full network deployment must use a dedicated native Ubuntu host/VM and validate namespace, bridge, VLAN, iproute2, nftables, and isolation prerequisites. Compose RTSP paths do not provision per-camera IP interfaces. Do not treat inventory addresses as real L2/L3 emulation.
