#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${1:-$ROOT/backups/cctv-range-$(date -u +%Y%m%dT%H%M%SZ).db}"
DEVICE_DEST="${DEST}.device-state.sqlite3"
mkdir -p "$(dirname "$DEST")"
docker compose -f "$ROOT/docker-compose.yml" exec -T api python -c 'import os, sqlite3; src=sqlite3.connect(os.environ["DATABASE_URL"].replace("sqlite:////", "/")); dst=sqlite3.connect("/tmp/range-backup.db"); src.backup(dst); dst.close(); src.close()'
docker compose -f "$ROOT/docker-compose.yml" cp api:/tmp/range-backup.db "$DEST"
docker compose -f "$ROOT/docker-compose.yml" exec -T api python -c 'import sqlite3; src=sqlite3.connect("/app/data/device-behavior.sqlite3"); dst=sqlite3.connect("/tmp/device-behavior-backup.sqlite3"); src.backup(dst); dst.close(); src.close()'
docker compose -f "$ROOT/docker-compose.yml" cp api:/tmp/device-behavior-backup.sqlite3 "$DEVICE_DEST"
chmod 600 "$DEST" "$DEVICE_DEST"
printf 'Control database backup written to %s\nDevice behavior backup written to %s\n' "$DEST" "$DEVICE_DEST"
