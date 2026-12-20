"""Linux operator. Keep secrets in Compose env files and output only public receipts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import uuid
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ROOTS = ('--input-root', '/work/inputs', '--output-root', '/work/build/site',
         '--release-root', '/runtime/releases', '--artifact-root', '/runtime/frontend')
PLAN = '/work/publication.json'
BANK = 'fc03e8605c4bf36a58e4f58f848fd048be6b30b3c99dad793a7d236f821819d4'
SELECTEL_TARGET = '/app/var/local/team/selectel.json'


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def capture(*cmd):
    if cmd[0] == 'git':
        # Docker Desktop can replace the source-root WSL bind mount during a run.
        # Enter a stable child before Git resolves its working directory.
        return subprocess.check_output(['git', '-C', str(ROOT), *cmd[1:]],
                                       cwd=ROOT / 'deploy', text=True).strip()
    return subprocess.check_output(cmd, text=True).strip()


def private(path):
    path = Path(path).resolve(strict=True)
    require(not path.is_relative_to(ROOT) and not ROOT.is_relative_to(path), 'Use a private path outside Git')
    return path


def compose_configuration(env):
    files = ['docker', 'compose', '--env-file', str(env), '-f', 'deploy/compose.yaml',
             '-f', 'deploy/compose.tls.yaml', '-f', 'deploy/compose.operator.yaml']
    command = [*files, '--profile', 'tools']
    config = json.loads(capture(*command, 'config', '--format', 'json'))
    source = config.get('x-mathstart-selectel-file', '')
    if source:
        require(isinstance(source, str) and Path(source).is_absolute(),
                'Use an absolute private MATHSTART_SELECTEL_FILE')
        require(private(source).is_file(), 'Selectel configuration must be an existing private file')
        command = [*files, '-f', 'deploy/compose.selectel.yaml', '--profile', 'tools']
        config = json.loads(capture(*command, 'config', '--format', 'json'))
    return command, config


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('env', type=private)
    actions = parser.add_subparsers(dest='action', required=True)
    for name in ('config', 'init-db', 'check', 'grants', 'status', 'verify'):
        actions.add_parser(name)
    preview = actions.add_parser('preview')
    preview.add_argument('profile')
    apply = actions.add_parser('apply')
    apply.add_argument('digest')
    apply.add_argument('--maintenance', action='store_true', required=True)
    for name in ('prepare', 'publish', 'switch', 'rollback'):
        action = actions.add_parser(name)
        action.add_argument('previous', help='Expected active RID or NONE on first installation')
        if name == 'publish':
            action.add_argument('digest')
            action.add_argument('owner', type=uuid.UUID)
        if name == 'rollback':
            action.add_argument('api_image')
            action.add_argument('edge_image')
        if name in ('switch', 'rollback'):
            action.add_argument('--compatible', required=True, action='store_true')
    for name in ('bank-preview', 'bank-first'):
        action = actions.add_parser(name)
        action.add_argument('bank', type=private)
        if name == 'bank-first':
            action.add_argument('digest')
    return parser.parse_args()


class Stack:
    def __init__(self, env):
        require(not any(k.startswith(('MATHSTART_', 'COMPOSE_')) for k in os.environ),
                'Use a clean operator shell without Compose or MathStart overrides')
        # Never print or persist the resolved Compose document.
        self.cmd, config = compose_configuration(env)
        self.selectel_enabled = bool(config.get('x-mathstart-selectel-file', ''))
        services = config['services']
        runtime = services['api']['environment']
        self.origin = runtime['MATHSTART_PUBLIC_ORIGIN']
        require(config['services']['db']['environment']['POSTGRES_USER'] == 'ms_admin'
                and services['db']['environment'].get('POSTGRES_PASSWORD')
                and len(runtime['MATHSTART_HTTP_SIGNING_KEY']) >= 32
                and len(services['release']['environment']['MATHSTART_SCHEMA_SIGNING_KEY']) >= 32
                and runtime['MATHSTART_HTTP_SIGNING_KEY'] != services['release']['environment']['MATHSTART_SCHEMA_SIGNING_KEY'],
                'Set administrator password and separate signing keys')
        edge = services['edge']['networks']['internal']['ipv4_address']
        require(json.loads(runtime['MATHSTART_TRUSTED_PROXIES']) == [edge], 'Trust only the configured edge')
        self.pins = json.loads(runtime['MATHSTART_PUBLIC_ARTIFACT_DIGESTS'])
        require(isinstance(self.pins, dict) and all(isinstance(d, str) and re.fullmatch('[a-f0-9]{64}', d)
                                                  for d in self.pins.values()), 'Invalid release pins')
        publisher = services['publisher']['environment']
        require(re.fullmatch(r'https://[A-Za-z0-9.-]+(:[0-9]+)?', self.origin)
                and self.origin == publisher['MATHSTART_PUBLIC_ORIGIN']
                and self.pins == json.loads(publisher['MATHSTART_PUBLIC_ARTIFACT_DIGESTS']),
                'Check HTTPS origin and pins in runtime and publisher')
        require(services['db']['environment']['POSTGRES_DB'] == 'mathstart', 'Unexpected database')
        for service, role in [('api', 'runtime'), ('publisher', 'publisher'), ('release', 'schema'),
                              ('grants', 'schema'), ('importer', 'importer')]:
            url = urlsplit(services[service]['environment']['MATHSTART_DATABASE_URL'])
            require((url.scheme, url.username, url.hostname, url.port, url.path, url.query, url.fragment) ==
                    ('postgresql+psycopg', 'ms_' + role, 'db', 5432, '/mathstart', '', '')
                    and url.password and url.password != 'REPLACE', 'Check private DSN for ' + service)
        volumes = config['volumes']
        require(volumes['database']['name'] != volumes['public']['name'], 'Separate volumes required')
        self.images = [services[name]['image'] for name in ('api', 'edge', 'builder')]
        require(all(re.search('(@sha256:[a-f0-9]{64}|:[a-f0-9]{40})$', image) for image in self.images),
                'Use a reviewed image digest or full commit tag')
        self.work = private(next(v['source'] for v in services['publisher']['volumes'] if v['target'] == '/work'))
        self.rid = self.work.name
        require(self.work.is_dir() and self.rid != 'NONE', 'Create a private work directory for a unique RID')
        require(re.fullmatch('[A-Za-z0-9_-]{1,120}', self.rid), 'Invalid release directory')
        self.lock = private(next(v['source'] for v in services['release']['volumes'] if v['target'] == '/plans'))
        require(self.lock.is_dir() and not self.lock.is_relative_to(self.work)
                and not self.work.is_relative_to(self.lock), 'Separate plans from handoff files')
        self.schema = '/plans/' + self.rid + '.json'
        self.selectel_marker = self.lock / 'selectel.state.json'
        self.selectel_identity = dict(version=1, project=config['name'],
                                     database_volume=volumes['database']['name'],
                                     public_volume=volumes['public']['name'])
        print(config['name'], volumes['database']['name'], volumes['public']['name'], self.rid, flush=True)
        print('Selectel overlay', 'enabled' if self.selectel_enabled else 'disabled', flush=True)

    def guard_selectel(self):
        retained = self.selectel_marker.exists()
        if retained:
            require(json.loads(self.selectel_marker.read_text()) == self.selectel_identity,
                    'Selectel state belongs to another stack or volume set')
        configured_before = False
        for container in capture(*self.cmd, 'ps', '--all', '--quiet', 'api').split():
            mounts = json.loads(capture('docker', 'inspect', '--format', '{{json .Mounts}}', container))
            configured_before |= any(mount.get('Destination') == SELECTEL_TARGET for mount in mounts)
        require(self.selectel_enabled or not (retained or configured_before),
                'Selectel was enabled. Restore MATHSTART_SELECTEL_FILE before switch or rollback')
        if self.selectel_enabled and not retained:
            # Persist before replacement. Even a failed deployment must retain this requirement.
            with self.selectel_marker.open('x') as output:
                os.chmod(self.selectel_marker, 0o600)
                json.dump(self.selectel_identity, output, sort_keys=True)
                output.flush()
                os.fsync(output.fileno())
            if os.name == 'posix':
                directory = os.open(self.lock, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)

    def dc(self, *args):
        subprocess.run([*self.cmd, *args], check=True)

    def tool(self, *args):
        self.dc('run', '--rm', '--no-deps', '-T', *args)

    def receipt(self, *args):
        raw = capture(*self.cmd, 'run', '--rm', '--no-deps', '-T', *args)
        return json.loads(raw.splitlines()[-1])

    def active(self, expected):
        status = self.receipt('publisher', 'status')
        require(status['operation'] is None, 'Pending publication. Inspect status and recover first')
        active = status['active']
        require((active['release_id'] if active else 'NONE') == expected, 'Unexpected active release')
        return active

    def prepare(self, previous):
        sha = capture('git', 'rev-parse', 'HEAD')
        require(not capture('git', 'status', '--porcelain'), 'Clean checkout required')
        require(all('@sha256:' in image or image.endswith(':' + sha) for image in self.images),
                'Image tag and checkout disagree')
        require(self.rid not in ('NONE', previous) and self.rid not in self.pins, 'Use a new RID')
        require(not any(self.work.iterdir()), 'Use a new empty handoff directory')
        self.tool('--entrypoint', 'mkdir', 'publisher', '/work/build')
        prepared = self.receipt('publisher', 'prepare-bootstrap', '--source-root', '/source',
                                '--source-sha', sha, '--release-id', self.rid,
                                '--input-root', '/work/inputs', '--changes', '/work/edition.json')
        built = self.receipt('builder', '--input-root', '/inputs', '--release-id', self.rid,
                             '--manifest-digest', prepared['manifest_digest'],
                             '--receipt-digest', prepared['input_receipt_digest'],
                             '--output', '/build/site', '--origin', self.origin)
        digest = built['output_manifest_digest']
        plan = self.receipt('publisher', 'plan', '--changes', '/work/edition.json', '--plan', PLAN,
                            '--origin', self.origin, '--output-digest', digest, *ROOTS)
        with (self.work / 'candidate.json').open('x') as out:
            json.dump(dict(sha=sha, images=self.images, plan=plan['plan_digest']), out)
        print('SHA', sha, 'RID', self.rid, 'output', digest, 'review plan', plan['plan_digest'])

    def publish(self, args, active):
        candidate = json.loads((self.work / 'candidate.json').read_bytes())
        require(candidate == dict(sha=capture('git', 'rev-parse', 'HEAD'), images=self.images, plan=args.digest)
                and not capture('git', 'status', '--porcelain'), 'Candidate changed. Stop and review')
        raw = (self.work / 'publication.json').read_bytes()
        require(hashlib.sha256(raw).hexdigest() == args.digest, 'Review exact plan digest')
        plan = json.loads(raw)
        require(plan['previous'] == active and plan['release_id'] == self.rid
                and plan['origin'] == self.origin and self.pins.get(self.rid) == plan['output_manifest_digest'],
                'Plan, origin, previous release or output pin mismatch')
        self.tool('publisher', 'publish', '--plan', PLAN, '--key', self.rid,
                  '--owner', str(args.owner), *ROOTS)
        self.active(self.rid)
        self.verify()

    def verify(self):
        for attempt in range(12):
            try:
                self.dc('exec', '-T', 'api', 'python', '-m', 'backend.health')
                code = capture('curl', '-q', '--noproxy', '*', '--silent', '--show-error',
                               '--max-time', '10', '--output', '/dev/null', '--write-out',
                               '%{http_code}', self.origin + '/')
                if code == '200':
                    print('READY, HTTPS 200')
                    return
            except subprocess.CalledProcessError:
                pass
            if attempt < 11:
                time.sleep(2)
        raise SystemExit('Readiness or HTTPS failed. Keep access closed and inspect status.')

    def bank(self, args):
        require(not args.bank.is_relative_to(self.work) and not args.bank.is_relative_to(self.lock)
                and args.bank.is_file() and hashlib.sha256(args.bank.read_bytes()).hexdigest() == BANK,
                'Unexpected bank file')
        bank = '/bank.json'
        mount = ('-v', str(args.bank) + ':' + bank + ':ro', 'importer', 'backend.assessment.cli')
        preview = self.receipt(*mount, 'preview', '--package', bank)
        require(preview['package_sha256'] == BANK and len(preview['publish']) == 150, 'Review edition')
        print('preview', len(preview['publish']), BANK)
        if args.action == 'bank-first':
            require(args.digest == BANK, 'Reviewed digest required')
            self.active(self.rid)
            self.receipt('importer', 'backend.content.import_pilot_knowledge', '--apply')
            result = self.receipt(*mount, 'publish', '--fresh', '--package', bank, '--reviewed-sha256', BANK)
            print('changed', result['changed'])
            require(result['changed'] == 150, 'Inspect existing bank before proceeding')

    def execute(self, args):
        action = args.action
        if action in ('switch', 'rollback'):
            self.guard_selectel()
        if action == 'config':
            self.dc('config', '-q')
        elif action == 'init-db':
            require(not capture(*self.cmd, 'ps', '-aq'), 'Use init-db only in a new project')
            self.dc('up', '-d', '--wait', 'db')
            with (ROOT / 'deploy/roles.sql').open('rb') as script:
                subprocess.run([*self.cmd, 'exec', '-T', 'db', 'psql', '-X', '-U', 'ms_admin',
                                '-d', 'mathstart'], stdin=script, check=True)
        elif action == 'preview':
            require(args.profile == 'FRESH' or re.fullmatch(r'TARGET_[0-9]{4}', args.profile),
                    'Only fresh and reviewed target upgrades supported')
            self.tool('release', 'preview', '--profile', args.profile, '--plan-file', self.schema)
        elif action == 'apply':
            self.tool('release', 'apply', '--plan-file', self.schema, '--maintenance',
                      '--reviewed-plan-sha256', args.digest)
            self.tool('release', 'check')
        elif action in ('check', 'grants'):
            self.tool('release', 'check')
            if action == 'grants':
                self.tool('grants')
        elif action == 'status':
            self.tool('publisher', 'status')
        elif action == 'verify':
            self.verify()
        elif action.startswith('bank-'):
            self.bank(args)
        else:
            active = self.active(args.previous)
            if action == 'prepare':
                self.prepare(args.previous)
            elif action == 'publish':
                self.publish(args, active)
            else:
                require(active or action != 'rollback', 'No active release for rollback')
                require(not active or args.previous in self.pins, 'Retain active pin')
                if action == 'rollback':
                    for image in (args.api_image, args.edge_image):
                        require(re.fullmatch(r'[a-z0-9._:/-]+@sha256:[a-f0-9]{64}', image),
                                'Rollback requires reviewed image digests')
                    # Only image substitutions change. Keep current DB, volumes, config and pins.
                    os.environ.update(MATHSTART_API_IMAGE=args.api_image, MATHSTART_EDGE_IMAGE=args.edge_image)
                self.tool('release', 'check')
                self.dc('up', '-d', '--no-deps', 'api')
                # nginx resolves api at startup. Refresh even if edge image did not change.
                self.dc('up', '-d', '--force-recreate', '--no-deps', 'edge')
                if active:
                    self.verify()


def main():
    os.chdir(ROOT)
    os.umask(0o077)
    args = arguments()
    stack = Stack(args.env)
    if args.action == 'config':
        stack.execute(args)
        return
    require(os.name == 'posix', 'Release commands require a Linux operator')
    import fcntl
    with (stack.lock / 'operator.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stack.execute(args)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, subprocess.CalledProcessError) as error:
        raise SystemExit(f'Stopped ({type(error).__name__}). Check private state before retrying.') from None
