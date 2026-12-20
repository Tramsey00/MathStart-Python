"""Explicit Docker lifecycle rehearsal with inert Python services and synthetic JSON.

No database, publication, provider request or LLM generation runs in this test.
It exercises the real operator switch/rollback Compose calls and mount protection.
Run from the checkout with --image pointing at an existing Python-capable API image.
All resources belong to a new project. Containers are stopped and retained on exit.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
from types import SimpleNamespace
import uuid
from unittest.mock import patch

from deploy import operate as op


def run(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs).strip()


def port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


def subnet():
    identities = run('docker', 'network', 'ls', '--quiet').split()
    networks = json.loads(run('docker', 'network', 'inspect', *identities)) if identities else []
    used = [ipaddress.ip_network(item['Subnet']) for network in networks
            for item in (network.get('IPAM', {}).get('Config') or []) if item.get('Subnet')]
    for number in range(128, 256):
        candidate = ipaddress.ip_network('172.30.' + str(number) + '.0/24')
        if not any(candidate.overlaps(item) for item in used if item.version == 4):
            return candidate
    raise RuntimeError('No free rehearsal subnet')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    args = parser.parse_args()
    os.chdir(op.ROOT)
    os.umask(0o077)
    project = 'ms_selectel_rehearsal_' + uuid.uuid4().hex[:12]
    parent = op.ROOT.parent / 'var' / 'tmp'
    parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix=project + '-', dir=parent)).resolve()
    for folder in ('work', 'plans', 'tls'):
        (root / folder).mkdir()
    provider = root / 'selectel.json'
    provider.write_text(json.dumps({'enabled': True, 'api_key': 'synthetic-not-a-provider-key'}))
    internal = subnet()
    edge_ip = str(internal.network_address + 10)
    for name, role in (('runtime', 'runtime'), ('schema', 'schema'), ('publish', 'publisher'), ('import', 'importer')):
        values = dict(MATHSTART_DATABASE_URL='postgresql+psycopg://ms_' + role + ':synthetic@db:5432/mathstart',
                      MATHSTART_PUBLIC_ORIGIN='https://mode.example', MATHSTART_PUBLIC_ARTIFACT_DIGESTS='{"B":"' + 'a' * 64 + '"}',
                      MATHSTART_TRUSTED_PROXIES=json.dumps([edge_ip]),
                      MATHSTART_HTTP_SIGNING_KEY='synthetic-http-' + 'a' * 40,
                      MATHSTART_SCHEMA_SIGNING_KEY='synthetic-schema-' + 'b' * 40)
        (root / (name + '.env')).write_text(''.join(k + '=' + v + '\n' for k, v in values.items()))
    (root / 'postgres.env').write_text('POSTGRES_DB=mathstart\nPOSTGRES_USER=ms_admin\nPOSTGRES_PASSWORD=synthetic\n')
    old_image = json.loads(run('docker', 'image', 'inspect', args.image))[0]['RepoDigests'][0]
    new_image = project + '-api:' + '2' * 40
    subprocess.run(['docker', 'build', '--network=none', '--pull=false', '-t', new_image, '-'],
                   input='FROM ' + args.image + '\nLABEL io.mathstart.mode-test="new"\n',
                   text=True, stdout=subprocess.DEVNULL, check=True)
    values = dict(MATHSTART_STACK=project, MATHSTART_API_IMAGE=old_image, MATHSTART_EDGE_IMAGE=old_image,
                  MATHSTART_BUILDER_IMAGE=old_image, MATHSTART_DATABASE_VOLUME=project + '_database',
                  MATHSTART_PUBLIC_VOLUME=project + '_public', MATHSTART_INTERNAL_SUBNET=str(internal),
                  MATHSTART_EDGE_IP=edge_ip, MATHSTART_HTTP_PORT=str(port()),
                  MATHSTART_HTTPS_PORT=str(port()), MATHSTART_PLAN_DIRECTORY=str(root / 'plans'),
                  MATHSTART_WORK=str(root / 'work'), MATHSTART_TLS_DIRECTORY=str(root / 'tls'),
                  MATHSTART_SELECTEL_FILE='')
    for name, filename in [('POSTGRES', 'postgres'), ('RUNTIME', 'runtime'), ('SCHEMA', 'schema'),
                           ('PUBLISH', 'publish'), ('IMPORT', 'import')]:
        values['MATHSTART_' + name + '_ENV_FILE'] = str(root / (filename + '.env'))
    env = root / 'stack.env'
    def save():
        env.write_text(''.join(k + '=' + v + '\n' for k, v in values.items()))
    save()
    override = root / 'inert.yaml'
    override.write_text('services:\n' + ''.join(
        '  ' + service + ':\n    command: [python, -c, "import time; time.sleep(3600)"]\n'
        '    healthcheck: {disable: true}\n' for service in ('api', 'edge')))
    original_capture = op.capture
    def inject(command):
        result = list(command)
        if 'deploy/compose.operator.yaml' in result and str(override) not in result:
            at = result.index('deploy/compose.operator.yaml') + 1
            result[at:at] = ['-f', str(override)]
        return result
    def capture(*command):
        return original_capture(*inject(command))
    def container(stack):
        identity = capture(*stack.cmd, 'ps', '--all', '--quiet', 'api')
        return json.loads(run('docker', 'inspect', identity))[0]

    class Lifecycle(op.Stack):
        def active(self, expected):
            return None if expected == 'NONE' else {'release_id': expected}
        def tool(self, *command):
            assert command == ('release', 'check')  # Schema CLI is covered by the separate PG tests.
        def verify(self):
            state = container(self)
            assert state['State']['Running']
            config = json.loads(capture(*self.cmd, 'config', '--format', 'json'))
            consumers = [name for name, service in config['services'].items()
                         if any(v.get('target') == op.SELECTEL_TARGET for v in service.get('volumes', []))]
            assert consumers == (['api'] if self.selectel_enabled else [])
            mounts = [m for m in state['Mounts'] if m['Destination'] == op.SELECTEL_TARGET]
            assert bool(mounts) == self.selectel_enabled
            networks = state['NetworkSettings']['Networks']
            assert (project + '_token_factory' in networks) == self.selectel_enabled
            if mounts:
                assert mounts[0]['RW'] is False
                assert Path(mounts[0]['Source']).name == 'selectel.json'
                run('docker', 'exec', state['Id'], 'python', '-c',
                    'import json; assert json.load(open("' + op.SELECTEL_TARGET + '"))["enabled"] is True')
    def stack():
        current = Lifecycle(env)
        current.cmd = inject(current.cmd)
        return current

    current = None
    try:
        for key in ('MATHSTART_DATABASE_VOLUME', 'MATHSTART_PUBLIC_VOLUME'):
            run('docker', 'volume', 'create', values[key])
        with patch('deploy.operate.capture', side_effect=capture):
            current = stack()
            current.execute(SimpleNamespace(action='switch', previous='NONE'))
            current.verify()
            assert not current.selectel_marker.exists()
            values['MATHSTART_SELECTEL_FILE'] = str(provider)
            save()
            current = stack()
            current.execute(SimpleNamespace(action='switch', previous='B'))
            assert current.selectel_marker.exists()
            first = container(current)['Id']
            values['MATHSTART_API_IMAGE'] = new_image
            save()
            current = stack()
            current.execute(SimpleNamespace(action='switch', previous='B'))
            assert container(current)['Id'] != first
            current.execute(SimpleNamespace(action='rollback', previous='B', api_image=old_image, edge_image=old_image))
            assert container(current)['Config']['Image'] == old_image
            for key in ('MATHSTART_API_IMAGE', 'MATHSTART_EDGE_IMAGE'):
                os.environ.pop(key, None)
            before = container(current)['Id']
            values['MATHSTART_SELECTEL_FILE'] = ''
            save()
            omitted = stack()
            for action in ('switch', 'rollback'):
                try:
                    omitted.execute(SimpleNamespace(action=action, previous='B'))
                    raise AssertionError('Provider omission accepted')
                except SystemExit as error:
                    assert 'Selectel was enabled' in str(error)
            assert container(omitted)['Id'] == before
            retained = current.selectel_marker.read_text()
            current.selectel_marker.unlink()
            try:
                omitted.guard_selectel()
                raise AssertionError('Existing provider mount ignored')
            except SystemExit as error:
                assert 'Selectel was enabled' in str(error)
            finally:
                current.selectel_marker.write_text(retained)
            omitted.dc('stop', 'api')
            current.selectel_marker.unlink()
            try:
                omitted.guard_selectel()
                raise AssertionError('Stopped API mount ignored')
            except SystemExit as error:
                assert 'Selectel was enabled' in str(error)
            finally:
                current.selectel_marker.write_text(retained)
            values['MATHSTART_SELECTEL_FILE'] = str(provider)
            save()
            print('PASS initial off, enable, replacement, rollback, omitted file, legacy and stopped mount guard')
    finally:
        for key in ('MATHSTART_API_IMAGE', 'MATHSTART_EDGE_IMAGE'):
            os.environ.pop(key, None)
        values['MATHSTART_SELECTEL_FILE'] = str(provider)
        save()
        if current:
            current.dc('stop', 'api', 'edge')
        print('Retained isolated project', project, 'and private test inputs', root)


if __name__ == '__main__':
    main()
