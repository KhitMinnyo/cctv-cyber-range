"""Read-only desired-state inspection over a private Unix socket (no privileges)."""
import argparse
import json
import os
import socketserver
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'config'))
from camera_manifest import load_cameras


def inventory():
    return {'source': 'manifest', 'runtime_verified': False, 'cameras': [
        {key: camera[key] for key in ('device_id', 'ip_address', 'mac_address', 'vlan')}
        for camera in load_cameras()]}


class Inspect(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(2)
        try:
            if self.rfile.readline(32) == b'inspect\n':
                result = inventory()
            else:
                result = {'error': 'unsupported operation'}
            self.wfile.write(json.dumps(result).encode() + b'\n')
        except (TimeoutError, BrokenPipeError, ConnectionResetError):
            return


def serve(path):
    parent = path.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
        raise ValueError('socket directory must be privately owned and mode 0700')
    inventory()  # validate before opening a listener
    with socketserver.UnixStreamServer(str(path), Inspect) as server:
        identity = path.lstat()
        try:
            server.serve_forever()
        finally:
            if path.exists() and os.path.samestat(identity, path.lstat()):
                path.unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('socket', type=Path)
    serve(parser.parse_args().socket)
