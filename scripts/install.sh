#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OS="$(uname -s)"
ARCH="$(uname -m)"
printf 'CCTV Cyber Range installer\nOS: %s\nArchitecture: %s\n' "$OS" "$ARCH"

if ! command -v docker >/dev/null 2>&1; then
  printf 'Docker Engine/CLI is required for Compose deployment. Install Docker Desktop on macOS or Docker Engine + Compose on Linux.\n' >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  printf 'Docker Compose v2 plugin is required.\n' >&2
  exit 1
fi
if [[ "$OS" == "Linux" ]]; then
  printf 'Linux kernel: %s\n' "$(uname -r)"
  if [[ ! -e /sys/fs/cgroup ]] || ! command -v ip >/dev/null 2>&1 || ! command -v nft >/dev/null 2>&1; then
    printf 'Warning: full network emulation prerequisites (cgroups, iproute2, nftables) are incomplete. Phase 1 dashboard mode remains available.\n'
  fi
else
  printf 'Compatibility mode only: Docker Desktop on macOS does not expose the required host namespaces, VLAN, nftables, and ARP control.\n'
fi
docker compose -f "$ROOT/docker-compose.yml" build
printf 'Images built. Start the range with scripts/start.sh.\n'
