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

Backend ONVIF tests use real loopback UDP SOAP-XML Probe/Resolve, WS-Security checks, and a separate uvicorn process with the independent `onvif-zeep`/Zeep client. RTSP interoperability is a separately gated test so missing binaries are explicitly marked skipped in a default run.

## RTSP Integration

Provide a MediaMTX release binary for the host and use `imageio-ffmpeg`'s packaged FFmpeg binary:

```sh
MEDIAMTX_BIN=/path/to/mediamtx \
FFMPEG_BIN="$(.venv/bin/python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" \
.venv/bin/python -m pytest -q backend/tests/test_rtsp_integration.py
```

The test binds MediaMTX to ephemeral loopback ports, publishes all 12 camera paths, verifies unique RTSP authentication and decoded resolution, proxies an authenticated HLS playlist/segment through FastAPI, then restarts the publisher with CAM-12 offline and verifies the stream status transition. It makes no host network configuration changes.

## Latest Results

- Backend: 15 passed with `MEDIAMTX_BIN` and `FFMPEG_BIN` set.
- RTSP: 12 unique streams, unique credentials, stream resolution, HLS proxy and offline transition passed.
- ONVIF: Device/Media/PTZ through independent Zeep, plus UDP Probe/Resolve parsed by the `WSDiscovery` package passed.
- Frontend: 4 Vitest/jsdom tests passed.
- TypeScript/Vite build passed; npm audit reported zero vulnerabilities.
- MediaMTX generated config validation, Compose YAML parse, shell syntax, and `git diff --check` passed.
- Docker Compose build/start, Docker multicast, Playwright, VLC, and native Linux network integration were not run because Docker/Linux tooling is unavailable here.
