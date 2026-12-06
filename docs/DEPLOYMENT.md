# Deployment

## Phase 1 Compose deployment

On a host with Docker Engine and Compose v2:

```sh
./scripts/install.sh
./scripts/start.sh
./scripts/health-check.sh
```

The frontend is bound to `127.0.0.1:8080`, the API to `127.0.0.1:8000`, and RTSP to `127.0.0.1:8554`. SQLite persists in the `range-data` named volume. Alembic upgrades execute during API startup. MediaMTX and FFmpeg publish a path per inventory camera. Configure `RTSP_PUBLISH_PASSWORD` and `RTSP_SECURE_PASSWORD` in `.env` before use. `./scripts/stop.sh` preserves the volume. `./scripts/backup.sh` exports SQLite. `./scripts/reset.sh` removes the volume after exact `RESET` confirmation.

## Host modes

- macOS/Docker Desktop: dashboard, API, and loopback RTSP compatibility mode.
- Native Linux network range: not implemented. No bridge, namespace, VLAN, firewall, DHCP/DNS, Kali interface, or network controller is provisioned by Compose.

Compose configuration was not built or run in the current environment because Docker is unavailable. No public port bindings or privileged host networking are configured.
