#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
docker compose -f "$ROOT/docker-compose.yml" run --rm stream-config
docker compose -f "$ROOT/docker-compose.yml" up -d
docker compose -f "$ROOT/docker-compose.yml" up -d --no-deps --force-recreate stream-publisher
printf 'Dashboard: http://localhost:8080\nAPI:       http://localhost:8000/docs\n'
