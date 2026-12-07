# Deployment

## Compose Compatibility Deployment

On a host with Docker Engine and Compose v2:

```sh
./scripts/install.sh
./scripts/start.sh
./scripts/health-check.sh
```

The frontend is bound to `127.0.0.1:8080`, the API to `127.0.0.1:8000`, RTSP to `127.0.0.1:8554`, HLS to `127.0.0.1:8888`, ONVIF HTTP to `127.0.0.1:8081`, and WS-Discovery UDP to `127.0.0.1:3702`. SQLite persists in the `range-data` named volume. Alembic upgrades execute during API startup. `scripts/start.sh` regenerates MediaMTX auth/path config from the canonical manifest and `.env` credential master before bringing services up. `scripts/install.sh` generates a random mode-600 `.env` if absent. `./scripts/stop.sh` preserves volumes. `./scripts/backup.sh` exports SQLite. `./scripts/reset.sh` removes database and generated MediaMTX volumes after exact `RESET` confirmation.

Camera publisher lifecycle actions are sent from the dashboard to FastAPI and forwarded over a private Compose listener protected by an HMAC-derived bearer token. The publisher control port is not host-published. Editing stream sources in the manifest requires restarting the publisher service to reload running FFmpeg processes.

## Host modes

- macOS/Docker Desktop: dashboard/API, RTSP/HLS, and ONVIF compatibility services. Multicast discovery through Docker Desktop is not verified.
- Native Linux network range: not implemented. No bridge, namespace, VLAN, firewall, DHCP/DNS, Kali interface, or network controller is provisioned by Compose.

Compose configuration was not built or run in the current environment because Docker is unavailable. No public port bindings or privileged host networking are configured.
