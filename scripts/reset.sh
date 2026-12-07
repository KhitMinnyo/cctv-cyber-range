#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
printf 'This removes the persistent control/device state and NVR media volumes. Type RESET to continue: '
read -r confirmation
if [[ "$confirmation" != "RESET" ]]; then printf 'Reset cancelled.\n'; exit 1; fi
docker compose -f "$ROOT/docker-compose.yml" down -v
printf 'Range containers, state databases, and NVR recordings removed.\n'
