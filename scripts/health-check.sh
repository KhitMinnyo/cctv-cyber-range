#!/usr/bin/env bash
set -euo pipefail
curl --fail --silent --show-error http://127.0.0.1:8000/api/health | python3 -c 'import json,sys; s=json.load(sys.stdin); print("API:",s["status"],"RTSP:",s["rtsp_status"],s["rtsp_online"],"/",s["rtsp_expected"]); assert s["rtsp_control_api"] in ("available", "not_configured")'
curl --fail --silent --show-error http://127.0.0.1:8081/health | python3 -c 'import json,sys; s=json.load(sys.stdin); print("ONVIF:",s["status"],s["onvif_devices"],"devices; WS-Discovery ready:",s["discovery_ready"]); assert s["status"] == "ok" and (not s["discovery_enabled"] or s["discovery_ready"])'
curl --fail --silent --show-error http://127.0.0.1:8080/ >/dev/null
printf 'Dashboard reachable at http://localhost:8080\n'
