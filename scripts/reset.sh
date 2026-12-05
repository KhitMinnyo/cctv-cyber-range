#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
printf 'This removes the persistent database volume, including all locally stored range state. Type RESET to continue: '
read -r confirmation
if [[ "$confirmation" != "RESET" ]]; then printf 'Reset cancelled.\n'; exit 1; fi
docker compose -f "$ROOT/docker-compose.yml" down -v
printf 'Range containers and persistent database volume removed.\n'
