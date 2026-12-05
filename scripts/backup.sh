#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${1:-$ROOT/backups/cctv-range-$(date -u +%Y%m%dT%H%M%SZ).db}"
mkdir -p "$(dirname "$DEST")"
docker compose -f "$ROOT/docker-compose.yml" exec -T api python -c 'import os, sqlite3; src=sqlite3.connect(os.environ["DATABASE_URL"].replace("sqlite:////", "/")); dst=sqlite3.connect("/tmp/range-backup.db"); src.backup(dst); dst.close(); src.close()'
docker compose -f "$ROOT/docker-compose.yml" cp api:/tmp/range-backup.db "$DEST"
printf 'Database backup written to %s\n' "$DEST"
