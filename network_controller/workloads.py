"""Unprivileged endpoint worker, PID 1 in a private PID namespace."""
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'streaming'))
from generate_config import build_config
import yaml


def main(endpoint, state):
    os.umask(0o077)
    state = Path(state)
    env = dict(os.environ, CAMERA_CONFIG_DIR=str(ROOT / 'config'))
    py = sys.executable
    if endpoint == 'nvr':
        env.update(RANGE_CAMERA_ROUTING='1', NVR_STORAGE_PATH=str(state))
        commands = [[py, '-m', 'uvicorn', 'app.nvr_service:app', '--host', '127.0.0.1', '--port', '8091']]
    else:
        from generate_config import load_manifest
        camera = next(c for c in load_manifest()[3]() if c['device_id'] == endpoint)
        address = camera['ip_address']
        env.update(RANGE_CAMERA_ID=endpoint, RTSP_HOST='127.0.0.1', STREAM_CONTROL_HOST='127.0.0.1',
                   DEVICE_STATE_PATH=str(state / 'device.sqlite3'))
        cert, key = str(state / 'tls.crt'), str(state / 'tls.key')
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                        '-subj', f'/CN={endpoint}', '-addext', f'subjectAltName=IP:{address}',
                        '-out', cert, '-keyout', key], check=True, stderr=subprocess.DEVNULL)
        config = state / 'media.yml'
        config.write_text(yaml.safe_dump(build_config(env['RTSP_CREDENTIAL_MASTER'], camera_id=endpoint)))
        commands = [['mediamtx', str(config)], [py, str(ROOT / 'streaming/publisher.py')],
                    [py, '-m', 'uvicorn', 'app.device_service:app', '--host', address, '--port', '8443',
                     '--ssl-keyfile', key, '--ssl-certfile', cert]]
    # The kernel tears down every descendant when namespace PID 1 exits.
    children = [subprocess.Popen(cmd, env=env, cwd=ROOT / 'backend') for cmd in commands]
    while all(child.poll() is None for child in children):
        time.sleep(.25)
    raise SystemExit('Endpoint workload exited')


if __name__ == '__main__':
    main(*sys.argv[1:])
