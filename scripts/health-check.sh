#!/usr/bin/env bash
set -euo pipefail
curl --fail --silent --show-error http://127.0.0.1:8000/api/health
printf '\n'
curl --fail --silent --show-error http://127.0.0.1:8080/ >/dev/null
printf 'Dashboard reachable at http://localhost:8080\n'
