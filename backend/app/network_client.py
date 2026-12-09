"""Bounded, read-only client for the optional local controller."""
import json
import os
import socket

from fastapi import APIRouter, HTTPException

from .camera_config import load_cameras

router = APIRouter()


@router.get('/api/network/desired-state')
def desired_state():
    path = os.getenv('NETWORK_INSPECT_SOCKET')
    if not path:
        raise HTTPException(503, 'Network inspection controller is not configured')
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(path)
            client.sendall(b'inspect\n')
            with client.makefile('rb') as stream:
                line = stream.readline(16385)
        if len(line) > 16384 or not line.endswith(b'\n'):
            raise ValueError('invalid frame')
        result = json.loads(line)
        expected = [{k: c[k] for k in ('device_id', 'ip_address', 'mac_address', 'vlan')}
                    for c in load_cameras()]
        if not isinstance(result, dict) or result.get('source') != 'manifest' or result.get('runtime_verified') is not False or result.get('cameras') != expected:
            raise ValueError('unexpected inventory')
        return {'source': 'manifest', 'runtime_verified': False, 'cameras': expected}
    except (OSError, ValueError, RecursionError):
        raise HTTPException(503, 'Network inspection unavailable or inventory mismatch') from None
