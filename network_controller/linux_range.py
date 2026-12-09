"""Supervise a host-disconnected topology in anonymous Linux network namespaces.

Foreground service: SIGTERM stops the range. EOF on private owner pipes also
releases namespaces if the supervisor dies. Never adopts an existing NIC.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
import shutil
import signal
import subprocess
import sys
import time
from contextlib import ExitStack

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'config'))
from camera_manifest import load_cameras
from network_manifest import network_manifest_path


def topology():
    cameras = {c['device_id']: c for c in load_cameras()}
    manifest = json.loads(network_manifest_path().read_text())
    if manifest['inter_segment_policy'] != 'default_deny':
        raise ValueError('Only default-deny routing is supported')
    segments = []
    for s in manifest['segments']:
        net = ipaddress.IPv4Network(s['cidr'])
        members = [(k, cameras[k]['ip_address'], cameras[k]['mac_address']) for k in s['camera_ids']]
        if not members:
            addr = net.network_address + 2
            if addr >= net.broadcast_address or str(addr) == s['gateway']:
                raise ValueError('No usable endpoint address')
            members = [(s['id'], str(addr), f'02:00:00:00:ff:{len(segments)+1:02x}')]
        segments.append((s, net.prefixlen, members))
    return segments


# The helper is already inside its new namespace before signalling readiness.
KEEPER = "import os,sys; print(os.readlink('/proc/self/ns/net'),flush=True); sys.stdin.buffer.read()"


def namespace(stack):
    proc = subprocess.Popen(['unshare', '--net', '--', sys.executable, '-I', '-c', KEEPER],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    def close():
        proc.stdin.close()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()
    stack.callback(close)
    identity = proc.stdout.readline().strip()
    if not identity or identity == os.readlink('/proc/self/ns/net'):
        raise RuntimeError('Failed to obtain isolated namespace')
    # Pin the namespace by fd; never issue commands via a reusable PID.
    fd = os.open(f'/proc/{proc.pid}/ns/net', os.O_RDONLY)
    stack.callback(os.close, fd)
    if os.readlink(f'/proc/self/fd/{fd}') != identity:
        raise RuntimeError('Namespace identity changed')
    return fd, proc


def execute(ns, *args, data=None):
    fd, proc = ns
    if proc.poll() is not None:
        raise RuntimeError('Namespace owner exited')
    subprocess.run(['nsenter', f'--net=/proc/self/fd/{fd}', '--', *map(str, args)],
                   input=data, text=True, check=True, timeout=10, pass_fds=(fd,))


def dnsmasq_config(segments):
    lines = ['no-resolv', 'no-hosts', 'domain-needed', 'local=/range.test/',
             'domain=range.test', 'bind-interfaces', 'dhcp-authoritative',
             'dhcp-leasefile=/dev/null', 'no-ping']
    index = 1
    for seg, prefix, members in segments:
        net = ipaddress.IPv4Network(seg['cidr'])
        gateway = ipaddress.IPv4Address(seg['gateway'])
        lines.extend([f'interface=e{index}', f'dhcp-range={net.network_address},static,{net.netmask},12h',
                      f'dhcp-option=tag:e{index},option:router,{gateway}',
                      f'dhcp-option=tag:e{index},option:dns-server,{gateway}'])
        for name, addr, mac in members:
            if not re.fullmatch(r'[a-zA-Z0-9-]{1,63}', name) or not re.fullmatch(r'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}', mac):
                raise ValueError('Invalid reservation identity')
            addr = ipaddress.IPv4Address(addr)
            lines.extend([f'dhcp-host={mac},{addr},{name.lower()},12h',
                          f'host-record={name.lower()}.range.test,{addr}'])
        index += 1 + len(members)
    return '\n'.join(lines) + '\n'


# The private control pipe closes on supervisor death. The helper remains the
# daemon's parent even after dnsmasq drops privileges inside the namespace.
DNS_OWNER = """
import os, select, subprocess, sys
p = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL, pass_fds=(int(sys.argv[1]),))
try:
    while p.poll() is None:
        if select.select([0], [], [], .25)[0] and not os.read(0, 1): break
finally:
    if p.poll() is None:
        p.terminate()
        try: p.wait(timeout=2)
        except subprocess.TimeoutExpired: p.kill(); p.wait()
sys.exit(p.returncode)
"""


def start_dns(stack, router, segments):
    fd, _ = router
    with tempfile.NamedTemporaryFile(mode='w', prefix='cctv-dns-', suffix='.conf') as conf:
        conf.write(dnsmasq_config(segments))
        conf.flush()
        execute(router, 'dnsmasq', '--test', f'--conf-file={conf.name}')
        # Pass an open config fd to avoid a race with temporary-file cleanup.
        with open(conf.name, 'rb') as source:
            dns = subprocess.Popen(['nsenter', f'--net=/proc/self/fd/{fd}', '--', sys.executable,
                                    '-I', '-c', DNS_OWNER,
                                    str(source.fileno()), 'dnsmasq', '--keep-in-foreground',
                                    f'--conf-file=/proc/self/fd/{source.fileno()}', '--pid-file='],
                                   stdin=subprocess.PIPE, pass_fds=(fd, source.fileno()))
    def stop():
        dns.stdin.close()
        dns.wait(timeout=5)
    stack.callback(stop)
    return dns


FIREWALL = '''table inet cctv_range {
 chain input { type filter hook input priority 0; policy drop; iifname "lo" accept; udp dport 53 accept; tcp dport 53 accept; udp sport 68 udp dport 67 accept; }
 chain forward { type filter hook forward priority 0; policy drop; counter drop; }
 chain output { type filter hook output priority 0; policy drop; oifname "lo" accept; ct state established,related accept; udp sport 67 udp dport 68 accept; }
}
'''


def firewall_config(segments):
    ports = {'management': 8443, 'nvr': 8554}
    cameras = [str(ipaddress.IPv4Address(ip)) for seg, _, members in segments
               if seg['camera_ids'] for _, ip, _ in members]
    if not cameras:
        return FIREWALL
    targets = '{ ' + ', '.join(cameras) + ' }'
    rules = []
    index = 1
    for seg, _, members in segments:
        if seg['id'] in ports:
            addr = ipaddress.IPv4Address(members[0][1])
            port = ports[seg['id']]
            rules.append(f'iifname "e{index}" ip saddr {addr} ip daddr {targets} tcp dport {port} ct state new,established accept;')
            rules.append(f'oifname "e{index}" ip saddr {targets} ip daddr {addr} tcp sport {port} ct state established ct direction reply accept;')
        index += 1 + len(members)
    return FIREWALL.replace('counter drop;', ' '.join(rules) + ' counter drop;')


def provision(stack, segments):
    switch = namespace(stack)
    router = namespace(stack)
    execute(router, 'nft', '-f', '-', data=firewall_config(segments))
    execute(router, 'sysctl', '-qw', 'net.ipv4.ip_forward=1')
    owners = {'switch': switch, 'router': router}
    execute(switch, 'ip', 'link', 'add', 'fabric', 'type', 'bridge', 'vlan_filtering', 1, 'vlan_default_pvid', 0)
    execute(switch, 'ip', 'link', 'set', 'fabric', 'up')
    used = {s['vlan_id'] for s, _, _ in segments}
    private = (v for v in range(4094, 0, -1) if v not in used)
    index = 0
    for s, prefix, members in segments:
        vlan = s['vlan_id'] or next(private)
        for name, addr, mac in [('router', s['gateway'], None)] + members:
            if name == 'router':
                ns = router
            else:
                if name in owners:
                    raise ValueError('Duplicate endpoint name')
                ns = owners[name] = namespace(stack)
            index += 1
            port, peer = f'p{index}', f'e{index}'
            execute(switch, 'ip', 'link', 'add', port, 'type', 'veth', 'peer', 'name', peer)
            # ip link accepts a target PID. It belongs to our direct child;
            # this single-threaded owner does not reap it during the move.
            if ns[1].poll() is not None:
                raise RuntimeError('Destination namespace owner exited')
            execute(switch, 'ip', 'link', 'set', peer, 'netns', ns[1].pid)
            execute(switch, 'ip', 'link', 'set', port, 'master', 'fabric')
            execute(switch, 'bridge', 'vlan', 'add', 'dev', port, 'vid', vlan, 'pvid', 'untagged')
            if name != 'router':
                execute(switch, 'bridge', 'link', 'set', 'dev', port, 'isolated', 'on')
            execute(ns, 'ip', 'link', 'set', 'lo', 'up')
            if mac:
                execute(ns, 'ip', 'link', 'set', peer, 'address', mac)
            execute(ns, 'ip', 'addr', 'add', f'{addr}/{prefix}', 'dev', peer)
            execute(ns, 'ip', 'link', 'set', peer, 'up')
            execute(switch, 'ip', 'link', 'set', port, 'up')
            if name != 'router':
                execute(ns, 'ip', 'route', 'add', 'default', 'via', s['gateway'])
    return owners


WORK_OWNER = """
import os, select, subprocess, sys
p = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL, pass_fds=(int(sys.argv[1]),))
try:
    while p.poll() is None:
        if select.select([0], [], [], .25)[0] and not os.read(0, 1): break
finally:
    if p.poll() is None: p.kill()
    p.wait()
sys.exit(p.returncode)
"""


def attach_workloads(stack, owners):
    import pwd
    account = pwd.getpwnam('cctv-range')
    if not account.pw_uid or not account.pw_gid:
        raise ValueError('Workload account must be unprivileged')
    workers = []
    for endpoint in [c['device_id'] for c in load_cameras()] + ['nvr']:
        state = stack.enter_context(tempfile.TemporaryDirectory(prefix='cctv-endpoint-'))
        os.chown(state, account.pw_uid, account.pw_gid)
        fd, _ = owners[endpoint]
        cmd = ['nsenter', f'--net=/proc/self/fd/{fd}', '--', 'unshare', '--pid', '--fork', '--kill-child',
               '--mount-proc', '--', 'setpriv', '--reuid', str(account.pw_uid), '--regid', str(account.pw_gid),
               '--clear-groups', '--no-new-privs', '--', sys.executable, '-I', str(ROOT / 'network_controller/workloads.py'), endpoint, state]
        worker = subprocess.Popen([sys.executable, '-I', '-c', WORK_OWNER, str(fd), *cmd], stdin=subprocess.PIPE,
                                  pass_fds=(fd,), env={'PATH': os.defpath + ':/usr/sbin:/usr/local/bin',
                                  'RTSP_CREDENTIAL_MASTER': os.environ['RTSP_CREDENTIAL_MASTER']})
        def close(p=worker):
            p.stdin.close()
            p.wait(timeout=10)
        stack.callback(close)
        workers.append(worker)
    return workers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply-disconnected', action='store_true')
    parser.add_argument('--with-workloads', action='store_true')
    args = parser.parse_args()
    if args.with_workloads and not args.apply_disconnected:
        parser.error('--with-workloads requires --apply-disconnected')
    segments = topology()
    if not args.apply_disconnected:
        print(json.dumps({'segments': segments, 'applied': False}, indent=2))
        return
    if sys.platform != 'linux' or os.geteuid() != 0:
        parser.error('apply requires a dedicated Linux VM and root')
    for tool in ('unshare', 'nsenter', 'ip', 'bridge', 'nft', 'sysctl', 'dnsmasq'):
        if not shutil.which(tool):
            parser.error('missing prerequisite: ' + tool)
    if args.with_workloads:
        if len(os.getenv('RTSP_CREDENTIAL_MASTER', '')) < 32:
            parser.error('workloads require RTSP_CREDENTIAL_MASTER (32+ characters)')
        for tool in ('setpriv', 'mediamtx', 'openssl', 'ffmpeg'):
            if not shutil.which(tool):
                parser.error('missing workload prerequisite: ' + tool)
    stopping = False
    def stop(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    with ExitStack() as stack:
        owners = provision(stack, segments)
        dns = start_dns(stack, owners['router'], segments)
        workers = attach_workloads(stack, owners) if args.with_workloads else []
        print(json.dumps({'namespace_pids': {k: p.pid for k, (_, p) in owners.items()}}), flush=True)
        while not stopping:
            if any(w.poll() is not None for w in workers) or dns.poll() is not None or any(p.poll() is not None for _, p in owners.values()):
                raise RuntimeError('Namespace owner lost; shutting down range')
            time.sleep(0.25)


if __name__ == '__main__':
    main()
