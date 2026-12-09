# Docker-only range with a Kali client

Use the base Compose stack for the lab services. The optional overlay places Kali on an internal client network shared only with the frontend. From Kali the web entry point is `http://frontend:8080/`; from the host it is `http://127.0.0.1:8080/`. The frontend remains on the backend network to serve its normal proxy routes. This is a web-client lab, not twelve separately addressable camera hosts or a DHCP/router simulation. It does not grant Kali direct RTSP, NVR control or database access. The overlay does not isolate the existing backend services from each other or change the base stack's host port bindings.

From the repository root on a Docker Compose v2 host, complete the base stack's environment setup in `docs/INSTALLATION.md`, then run:

```sh
range() { docker compose -f docker-compose.yml -f compose.kali.yml --profile client "$@"; }
range config --quiet
range up -d --build
range ps
range exec kali bash
```

Kali has no published ports, Docker socket, host volume or added capabilities. The rolling image is minimal; the internal network is not intended for installing packages. For reproducible training, prebuild a client image with the approved tools and pin its digest before class.

## Runtime acceptance procedure

1. Confirm expected services are running or healthy and the one-shot configuration job exited successfully. Inspect network membership: only Kali and the frontend should join the client network; Kali must not join the default network.
2. From Kali, use `bash -c 'exec 3<>/dev/tcp/frontend/8080; printf "HEAD / HTTP/1.0\r\nHost: frontend\r\n\r\n" >&3; head -n 1 <&3'` to confirm an HTTP response. This checks the web entry point, not camera playback.
3. From the host dashboard, verify all twelve feeds decode. Stop one publisher using its dashboard control, confirm another feed remains live, then restart the stopped publisher and confirm playback resumes. Verify a new NVR recording can be played, not just listed.
4. Restart the NVR and verify a previous recording remains playable. Run `range down` (without `-v`) and confirm the project containers and client network are gone. Bring the stack up again and verify the stored recording survives. Record actual observations separately from expected results.

## Observed Docker Desktop overlay run

- Merged config validated. The internal client network contained only Kali and the frontend; Kali had no second network. Kali received HTTP 200 from the frontend.
- Chromium decoded all twelve feeds, both before teardown and after recreation. Using the dashboard API, CAM-12 went offline while CAM-01 remained online; CAM-12 returned online after start. The separate dashboard mouse stop/start test timed out. An additional browser check did not confirm continuous peer playback during the stop. UI recovery acceptance is **not passed**.
- A newly completed CAM-11 recording decoded to the same first-frame checksum before NVR restart, after restart, and after Compose teardown/recreation without volume deletion. This is a single-clip persistence check, not evidence that all recordings succeeded: the sampled 100 inventory rows included 73 failed, 18 completed and 9 recording.
- Project containers and the client network were absent after teardown. The stack was brought back up.
