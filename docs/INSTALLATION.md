# Installation

## Docker Compose

Run `./scripts/install.sh`, then `./scripts/start.sh`. The installer checks Docker/Compose and identifies macOS compatibility mode. The dashboard binds to loopback at port 8080; the API at port 8000. Use `./scripts/health-check.sh`, `./scripts/stop.sh`, `./scripts/backup.sh`, or the confirmed destructive `./scripts/reset.sh` as needed.

## Local development

Requires Python 3.10+ recommended and Node.js 20+. From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
make dev-api
```

In another terminal install frontend packages from `frontend/` and run `npm run dev`. The development UI is served on port 5173 and proxies the API to port 8000.

## Full Linux networking

Not available in Phase 1. A future full network deployment must use a dedicated native Ubuntu host/VM and validate namespace, bridge, VLAN, iproute2, nftables, and isolation prerequisites. Do not treat Compose connectivity or the inventory's metadata addresses as real L2/L3 emulation.
