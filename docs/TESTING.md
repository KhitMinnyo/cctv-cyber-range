# Testing

## Install Test Dependencies

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
cd frontend && npm install
```

## Unit, ONVIF, and Frontend Tests

```sh
.venv/bin/python -m pytest -q
cd frontend && npm test && npm run build && npm audit
```

Backend ONVIF tests use real loopback UDP SOAP-XML Probe/Resolve, WS-Security checks, and a separate uvicorn process with the independent `onvif-zeep`/Zeep client. RTSP and NVR interoperability are separately gated tests so missing binaries are explicitly marked skipped in a default run.

## RTSP Integration

Provide a MediaMTX release binary for the host and use `imageio-ffmpeg`'s packaged FFmpeg binary:

```sh
MEDIAMTX_BIN=/path/to/mediamtx \
FFMPEG_BIN="$(.venv/bin/python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" \
.venv/bin/python -m pytest -q backend/tests/test_rtsp_integration.py
```

The test binds MediaMTX and publisher control to ephemeral loopback ports, publishes and decodes all 12 camera paths with per-camera credentials, verifies wrong/anonymous/cross-camera and publisher authentication rejection, checks per-camera dimensions and changing/camera-distinct frames, reads the `camera01` compatibility alias, proxies an authenticated HLS playlist/segment through FastAPI, then stops and starts only CAM-12 through the API and verifies the other 11 stay online. It makes no host network configuration changes.

## NVR Integration

With the same native MediaMTX and FFmpeg binaries, `backend/tests/test_nvr_integration.py` starts the real synthetic RTSP publishers, records two cameras concurrently, then enables and decodes all 12. It also verifies MP4 byte ranges/playback through the main API proxy, snapshots, scheduled and frame-difference motion recording, quota refusal and active-job cutoff, and restart recovery of the persistent recording index/files. Unit tests cover retention expiry deletion and interrupted partial cleanup. No Docker or host network configuration is involved.

## Device Behavior Integration

`backend/tests/test_device_network_integration.py` starts the dual HTTP/HTTPS device emulator on ephemeral loopback ports and uses independent HTTP and TLS clients. It covers all seven profiles, profile-specific transport, per-device Basic auth, synthetic banners, misconfigured read-only access, service/network/restart state, device health, persistent SSE events, and the DVR/NVR identity. Store/API tests cover credential hashing/rotation, configuration persistence/export/import, RTSP publisher lifecycle, and ONVIF service gating. The TLS certificate is locally generated and self-signed.

## Security Scenario Integration

`backend/tests/test_security_scenarios.py` activates each runtime-capable HTTP/NVR scenario against a real device-emulator HTTP listener, uses independent requests for both vulnerable and reset behavior, and checks verified findings/evidence. The RTSP scenario integration starts MediaMTX with the device service's external-auth callback, publishes the synthetic cameras, proves anonymous reads fail before activation, decodes a JPEG frame from only the selected camera while active, verifies the finding, then resets and proves access fails again. The VLAN scenario is expected to remain blocked until actual Phase 3 Linux networking exists.

## Browser E2E

Install the Playwright Chromium browser with `cd frontend && npx playwright install chromium`. Then run the test with a native MediaMTX binary; the setup starts RTSP publishers, FastAPI, and Vite on loopback-only ephemeral/local ports and tears them down afterward:

```sh
MEDIAMTX_BIN=/path/to/mediamtx npm run test:e2e
```

The browser test verifies that all 12 HLS `<video>` elements decode frames and that the dashboard can stop/restart one camera while its peers remain online. This is a native-process integration test, not a Docker Compose test.

## Latest Results

- Backend: 50 passed with `MEDIAMTX_BIN` and `FFMPEG_BIN` set, including RTSP, NVR, device behavior, ONVIF, and security scenario integrations.
- RTSP: all 12 main paths decoded and authenticated; bad/anonymous/cross-camera/publisher auth failed as expected; compatibility alias, dimensions, changing camera-labeled frames, HLS proxy, offline and reconnection passed.
- ONVIF: Device/Media/PTZ through independent Zeep, plus UDP Probe/Resolve parsed by the `WSDiscovery` package passed.
- Frontend: 18 Vitest/jsdom tests passed.
- Browser: 2 Playwright/Chromium E2E tests passed; all 12 video elements decoded RTSP-derived HLS and per-camera stop/reconnect worked.
- NVR: two simultaneous streams and all 12 were recorded and decoded; scheduled/motion capture, range playback, snapshots, retention, quota enforcement, and restart recovery passed.
- Device behavior: independent HTTP/HTTPS profile clients and service/auth/lifecycle/events/configuration tests passed.
- Scenarios: actual RTSP anonymous frame read was enabled only for CAM-01, verified, and denied after reset; HTTP scenario vulnerable/remediated checks and evidence-backed finding lifecycle passed.
- TypeScript/Vite build passed; npm audit reported zero vulnerabilities.
- MediaMTX generated config validation, Compose YAML parse, shell syntax, and `git diff --check` passed.
- Desired topology validation passed for all five `10.10.x.x` segments; it verifies configuration only and does not provision Linux networking.
- The native suite does not validate Compose. The subsequent [Compose deployment review](COMPOSE_REVIEW.md) covers actual build/start, media, SOAP and volume checks. TLS-key permissions, host multicast traversal, VLC and native Linux networking were not validated by that review.

## Phase 1 Linux network boundary

Phase 1 acceptance requires positive and negative tests on the dedicated Ubuntu VM. Record the namespace, source, destination and expected decision for each path. Pair each denied probe with an allowed control and a matching drop counter: a timeout alone does not establish firewall enforcement.
