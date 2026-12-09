import json
import socketserver
import tempfile
from threading import Thread

from fastapi.testclient import TestClient
from app.camera_config import load_cameras
from app.main import app


def test_inspection_requires_configuration(monkeypatch):
    monkeypatch.delenv('NETWORK_INSPECT_SOCKET', raising=False)
    assert TestClient(app).get('/api/network/desired-state').status_code == 503


def test_inspection_uses_fixed_request_and_checks_identities(monkeypatch):
    rows = [{k: c[k] for k in ('device_id', 'ip_address', 'mac_address', 'vlan')} for c in load_cameras()]
    replies = [{'source': 'manifest', 'runtime_verified': False, 'cameras': rows},
               {'source': 'manifest', 'runtime_verified': False, 'cameras': rows[:-1]}]
    requests = []

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            requests.append(self.rfile.readline(32))
            self.wfile.write(json.dumps(replies.pop(0)).encode() + b'\n')

    with tempfile.TemporaryDirectory(dir='.') as directory:
        path = directory + '/sock'
        monkeypatch.setenv('NETWORK_INSPECT_SOCKET', path)
        with socketserver.UnixStreamServer(path, Handler) as server:
            worker = Thread(target=server.serve_forever)
            worker.start()
            try:
                client = TestClient(app)
                response = client.get('/api/network/desired-state')
                assert response.status_code == 200
                assert response.json()['runtime_verified'] is False
                assert response.json()['cameras'] == rows
                assert client.get('/api/network/desired-state').status_code == 503
                assert requests == [b'inspect\n'] * 2
            finally:
                server.shutdown()
                worker.join()
