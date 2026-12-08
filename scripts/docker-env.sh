#!/usr/bin/env bash
# Shared deployment prerequisites. Source from a deployment script.
require_docker() {
  if ! command -v docker >/dev/null 2>&1 && [[ "$(uname -s)" == "Darwin" ]]; then
    local cli_dir
    for cli_dir in "$HOME/.docker/bin" "/Applications/Docker.app/Contents/Resources/bin" "$HOME/Applications/Docker.app/Contents/Resources/bin"; do
      if [[ -x "$cli_dir/docker" ]]; then
        export PATH="$cli_dir:$PATH"
        break
      fi
    done
  fi
  if ! command -v docker >/dev/null 2>&1; then
    printf 'Docker CLI was not found in PATH or the standard Docker Desktop locations.\nOn macOS, open Docker Desktop > Settings > Advanced and enable Docker CLI tools installation, then open a new terminal.\nOn Linux, install Docker Engine and the Compose v2 plugin.\n' >&2
    return 1
  fi
  if ! docker compose version >/dev/null 2>&1; then
    printf 'Docker CLI found, but the Compose v2 plugin is unavailable. Repair or update your Docker installation.\n' >&2
    return 1
  fi
  if ! docker info >/dev/null 2>&1; then
    printf 'Docker CLI and Compose found, but the Docker daemon is unreachable. Wait until Docker Desktop reports the engine is running.\nCheck docker context show, docker context ls, and docker info in this terminal; also check any DOCKER_HOST or DOCKER_CONTEXT overrides.\n' >&2
    return 1
  fi
}
