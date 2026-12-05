# Testing

## Commands

From the repository root after installing `backend/requirements-dev.txt` and frontend npm dependencies:

```sh
.venv/bin/python -m pytest -q
cd frontend && npm test && npm run build && npm audit
```

Backend tests run against a temporary database and cover health metadata, inventory uniqueness/count, non-fabricated lab/finding values, JPEG frame validity, adoption of an existing unversioned device table without dropping its 12 records, and refusal to downgrade/drop adopted data. Frontend tests cover search, VLAN filtering, list layout, offline indicators, and disabled unimplemented navigation.

## Latest verified results

- Backend: 5 passed.
- Frontend: 3 passed.
- TypeScript check + Vite production build: passed.
- `npm audit`: zero reported vulnerabilities.
- Shell syntax and `git diff --check`: passed.
- Docker Compose, Playwright/browser automation, RTSP, ONVIF, and Linux network integration: not run. Docker, FFmpeg, and Linux networking tools are unavailable on the current macOS host.
