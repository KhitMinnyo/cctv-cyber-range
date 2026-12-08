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
if [[ ! -f "$ROOT/.env" ]]; then
  if ! command -v openssl >/dev/null 2>&1; then
    printf 'OpenSSL is required to generate the private camera credential master key.\n' >&2
    exit 1
  fi
  printf 'RTSP_CREDENTIAL_MASTER=%s\nCAMERA_OFFLINE_IDS=\nNVR_MAX_STORAGE_BYTES=107374182400\nNVR_RETENTION_DAYS=14\nNVR_SEGMENT_SECONDS=60\nENABLE_SECURITY_SCENARIOS=false\nSCENARIO_LAB_ISOLATION_ACK=\nSCENARIO_LAB_ID=\n' "$(openssl rand -hex 32)" > "$ROOT/.env"
  chmod 600 "$ROOT/.env"
  printf 'Created a local .env with a random camera credential master key.\n'
fi
credential_master=""
while IFS='=' read -r key value; do
  if [[ "$key" == "RTSP_CREDENTIAL_MASTER" ]]; then credential_master="$value"; break; fi
done < "$ROOT/.env"
if [[ ! "$credential_master" =~ ^[[:xdigit:]]{64}$ ]]; then
  printf 'RTSP_CREDENTIAL_MASTER in .env must be 64 hexadecimal characters. Run scripts/install.sh without an existing .env to generate one.\n' >&2
  exit 1
fi
if [[ "$OS" == "Linux" ]]; then
  printf 'Linux kernel: %s\n' "$(uname -r)"
  if [[ ! -e /sys/fs/cgroup ]] || ! command -v ip >/dev/null 2>&1 || ! command -v nft >/dev/null 2>&1; then
    printf 'Warning: Linux namespace, bridge, and firewall prerequisites are incomplete. Compose application/protocol mode does not provision a lab network.\n'
  fi
else
  printf 'Compatibility mode only: Docker Desktop on macOS does not expose independent camera interfaces, VLANs, ARP, or host nftables.\n'
fi
docker compose -f "$ROOT/docker-compose.yml" build
printf 'Images built. Start the range with scripts/start.sh.\n'
