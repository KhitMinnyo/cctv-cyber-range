# Testing

## Commands

From the repository root after installing `backend/requirements-dev.txt` and frontend npm dependencies:

```sh
.venv/bin/python -m pytest -q
cd frontend && npm test && npm run build && npm audit
```

To run the RTSP integration test, provide a local MediaMTX binary and use the FFmpeg binary installed through `imageio-ffmpeg`:

```sh
MEDIAMTX_BIN=/path/to/mediamtx \
FFMPEG_BIN="$(.venv/bin/python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" \
.venv/bin/python -m pytest -q backend/tests/test_rtsp_integration.py
```

Backend tests run against a temporary database and cover health metadata, inventory uniqueness/count, non-fabricated lab/finding values, JPEG frame validity, adoption of an existing unversioned device table without dropping its 12 records, and refusal to downgrade/drop adopted data. Frontend tests cover search, VLAN filtering, list layout, offline indicators, and disabled unimplemented navigation.

## Latest verified results

- Backend: 7 passed with `MEDIAMTX_BIN` and `FFMPEG_BIN` configured.
- Frontend: 3 passed.
- RTSP integration: MediaMTX v1.22.1 + FFmpeg verified 12 ready paths, anonymous vulnerable-path playback, secure-path auth rejection, authenticated playback, and MediaMTX API status mapping.
- TypeScript check + Vite production build: passed.
- `npm audit`: zero reported vulnerabilities.
- Shell syntax and `git diff --check`: passed.
- Docker Compose build/start, Playwright/browser automation, ONVIF, and Linux network integration: not run. Docker and Linux networking tools are unavailable on the current macOS host. RTSP used a downloaded native MediaMTX binary and `imageio-ffmpeg`, not Compose.
