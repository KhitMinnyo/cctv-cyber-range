#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/docker-env.sh"
require_docker
if [[ ! -f "$ROOT/.env" ]]; then
  printf 'Missing .env. Run scripts/install.sh first.\n' >&2
  exit 1
fi
docker compose -f "$ROOT/docker-compose.yml" run --rm stream-config
docker compose -f "$ROOT/docker-compose.yml" up -d
printf 'Dashboard: http://localhost:8080\nAPI:       http://localhost:8000/docs\n'
