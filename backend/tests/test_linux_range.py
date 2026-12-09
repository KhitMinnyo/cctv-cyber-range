import importlib.util
from pathlib import Path
from types import SimpleNamespace

path = Path(__file__).resolve().parents[2] / 'network_controller/linux_range.py'
spec = importlib.util.spec_from_file_location('linux_range', path)
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)


def test_disconnected_topology_commands(monkeypatch):
    calls = []
    count = iter(range(100, 150))
    def namespace(_):
        pid = next(count)
        return pid, SimpleNamespace(pid=pid, poll=lambda: None)
    def execute(ns, *args, data=None):
        calls.append((ns[0], args, data))
    monkeypatch.setattr(controller, 'namespace', namespace)
    monkeypatch.setattr(controller, 'execute', execute)
    owners = controller.provision(None, controller.topology())
    assert len(owners) == 17
    router = owners['router'][0]
    assert calls[0] == (router, ('nft', '-f', '-'), controller.firewall_config(controller.topology()))
    assert 'chain forward { type filter hook forward priority 0; policy drop;' in controller.FIREWALL
    routes = [(ns, cmd) for ns, cmd, _ in calls if cmd[:4] == ('ip', 'route', 'add', 'default')]
    assert len(routes) == 15 and all(ns != router for ns, _ in routes)
    assert sum(cmd[-2:] == ('isolated', 'on') for _, cmd, _ in calls) == 15
    vlans = [cmd[cmd.index('vid') + 1] for _, cmd, _ in calls if cmd[:3] == ('bridge', 'vlan', 'add')]
    assert vlans.count(10) == vlans.count(20) == 7 and vlans.count(30) == 2
    assert all(ns in {owner[0] for owner in owners.values()} for ns, _, _ in calls)


def test_private_dns_and_dhcp_reservations_follow_router_interfaces():
    segments = controller.topology()
    lines = controller.dnsmasq_config(segments).splitlines()
    assert 'no-resolv' in lines and not any(line.startswith('server=') for line in lines)
    assert [line for line in lines if line.startswith('interface=')] == [
        'interface=e1', 'interface=e3', 'interface=e10', 'interface=e17', 'interface=e19']
    assert len([line for line in lines if line.startswith('dhcp-range=') and ',static,' in line]) == 5
    for _, _, members in segments:
        for name, address, mac in members:
            assert f'dhcp-host={mac},{address},{name.lower()},12h' in lines
            assert f'host-record={name.lower()}.range.test,{address}' in lines
    assert 'chain forward { type filter hook forward priority 0; policy drop; counter drop; }' in controller.FIREWALL


def test_scoped_forwarding_has_no_attacker_or_wildcard_service_grant():
    policy = controller.firewall_config(controller.topology()).split('chain forward')[1].split('chain output')[0]
    assert policy.count('ct state new,established accept;') == 2
    assert 'iifname "e1" ip saddr 10.10.10.2' in policy and 'tcp dport 8443' in policy
    assert 'iifname "e17" ip saddr 10.10.40.2' in policy and 'tcp dport 8554' in policy
    assert '10.10.50.' not in policy and 'policy drop;' in policy
    assert policy.count('ct state established ct direction reply accept;') == 2


def test_endpoint_attachment_uses_only_camera_and_nvr_namespaces(monkeypatch, tmp_path):
    from contextlib import ExitStack
    import pwd
    import tempfile
    launched = []
    closed = []
    owners = {name: (i, None) for i, name in enumerate(
        ['management', 'router', 'switch', 'kali', 'nvr'] + [c['device_id'] for c in controller.load_cameras()])}
    monkeypatch.setattr(pwd, 'getpwnam', lambda _: SimpleNamespace(pw_uid=1001, pw_gid=1001))
    monkeypatch.setattr(controller.os, 'chown', lambda *_: None)
    monkeypatch.setenv('RTSP_CREDENTIAL_MASTER', 'x' * 32)
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path))
    def spawn(cmd, **kwargs):
        endpoint = cmd[-2]
        assert kwargs['pass_fds'] == (owners[endpoint][0],)
        assert '--no-new-privs' in cmd and '--kill-child' in cmd
        launched.append(endpoint)
        return SimpleNamespace(stdin=SimpleNamespace(close=lambda: closed.append(endpoint)), wait=lambda timeout: 0)
    monkeypatch.setattr(controller.subprocess, 'Popen', spawn)
    with ExitStack() as stack:
        assert len(controller.attach_workloads(stack, owners)) == 13
    assert set(launched) == {'nvr'} | {c['device_id'] for c in controller.load_cameras()}
    assert closed == launched[::-1] and not list(tmp_path.iterdir())
