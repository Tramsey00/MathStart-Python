"""Container-only local orchestration around the existing schema/Content CLIs.

The PowerShell entry point owns Compose. This process never calls Docker or Git
mutation commands. Exit 42 means a concrete immutable plan awaits human review.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import team_local as team

LOCAL = ROOT / 'var/compose'
STATE = LOCAL / 'state.json'
PRIVATE = LOCAL / 'api-env.json'
SCHEMA = LOCAL / 'schema-env.json'
SECRETS = LOCAL / 'secrets.json'
REVIEW = LOCAL / 'review.json'
SERVING = Path('/runtime/serving')
RUNTIME_WORK = Path('/runtime/work')


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


@contextmanager
def exclusive():
    import fcntl
    # This is an advisory process lock in the Linux-owned runtime volume, not a
    # Windows bind mount. An interrupted command cannot strand a lock file.
    with Path('/runtime/operator.lock').open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def git(*arguments):
    result = subprocess.run(['git', '-c', 'safe.directory=' + str(ROOT), *arguments], cwd=ROOT,
                            capture_output=True, timeout=180)
    if result.returncode:
        # Report only known Git diagnoses. Stderr may contain URLs, paths or config values.
        stderr = result.stderr[:4096].decode('utf-8', errors='replace')
        diagnosis = next((message for message in (
            'not a git repository', 'detected dubious ownership', 'unknown revision',
            'bad object', 'index file corrupt', 'Permission denied',
        ) if message in stderr), 'Git stderr omitted')
        raise RuntimeError(f'Git {arguments[0]} failed (exit {result.returncode}): {diagnosis}')
    return result.stdout.decode('utf-8').strip()


def fingerprint(paths):
    names = git('ls-files', '-z', '--', *paths).split('\0')
    rows = {}
    for name in names:
        if name and not name.startswith(('frontend/tests/', 'frontend/e2e/', 'docs/ux/theme.registry.json')):
            path = ROOT / name
            rows[name] = sha256(path.read_bytes()).hexdigest()
    return sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def dependency_digest():
    return fingerprint(['frontend/package.json', 'frontend/package-lock.json'])


def migration_files():
    return {name: sha256((ROOT / name).read_bytes()).hexdigest()
            for name in git('ls-files', '-z', '--', 'backend/migrations/versions').split('\0') if name}


def content_digest(*, dev=False):
    # UI modules are read by Vite. Routing remains a publication input.
    return fingerprint(['curriculum', 'site_content', 'static',
        *(['frontend/src/shared/routing', 'frontend/src/server',
           'frontend/src/app/routes.ts', 'frontend/src/app/route-foundation.ts']
          if dev else ['frontend/src']),
        'frontend/public_design.py', 'frontend/rendering.py', 'frontend/build_public.py',
        'frontend/build_input.py', 'frontend/prepare_public.py', 'frontend/vite.config.ts',
        'frontend/react-router.config.ts', 'frontend/package.json', 'frontend/package-lock.json',
        'frontend/scripts/production-boundary.mjs', 'frontend/scripts/shell-reference.mjs',
        'backend/content', 'backend/models', 'backend/infrastructure/http/contracts.py',
        'backend/infrastructure/http/transport.py', 'requirements.lock',
        'backend/requirements.lock', 'backend/infrastructure/http/requirements.lock',
        'deploy/Dockerfile', '.dockerignore',
        'specs/migration/r02-v1'])


def public_origin():
    raw = os.environ.get('MATHSTART_DEV_PUBLIC_PORT', '8131')
    if not raw.isascii() or not raw.isdecimal() or not 1024 <= int(raw) <= 65535 or int(raw) == 8132:
        raise RuntimeError('Invalid Compose public port')
    return f'http://127.0.0.1:{int(raw)}'


def check_public_origin():
    origin = public_origin()
    if any(read(path).get('MATHSTART_PUBLIC_ORIGIN') != origin for path in (PRIVATE, SCHEMA)):
        raise RuntimeError('Saved publication origin does not match the Compose public port')


def configure():
    if PRIVATE.exists() or SCHEMA.exists() or SECRETS.exists():
        if not all(path.exists() for path in (PRIVATE, SCHEMA, SECRETS, STATE)):
            raise RuntimeError('Partial private configuration; inspect it instead of regenerating credentials')
        check_public_origin()
        return read(STATE)
    import psycopg
    from psycopg import sql
    passwords = {key: secrets.token_urlsafe(36) for key in ('schema', 'runtime')}
    passwords['admin'] = os.environ['POSTGRES_PASSWORD']
    # Only the new Compose DB is addressed; no host DB or external env fallback.
    with psycopg.connect(host='db', dbname='mathstart_dev', user='local_admin',
                        password=passwords['admin'], autocommit=True) as connection:
        if connection.execute("SELECT EXISTS(SELECT 1 FROM pg_tables WHERE schemaname='public')").fetchone()[0]:
            raise RuntimeError('Unowned/nonempty DB: refusing initial setup')
        for role, key in (('local_schema', 'schema'), ('local_runtime', 'runtime')):
            connection.execute(sql.SQL('CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}')
                .format(sql.Identifier(role), sql.Literal(passwords[key])))
        connection.execute('ALTER DATABASE mathstart_dev OWNER TO local_schema')
        connection.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
        connection.execute('GRANT USAGE, CREATE ON SCHEMA public TO local_schema')
        connection.execute('GRANT USAGE ON SCHEMA public TO local_runtime')
    values = {'MATHSTART_DB_BACKEND': 'postgresql',
        'MATHSTART_DATABASE_URL': 'postgresql+psycopg://local_runtime:' + passwords['runtime'] + '@db:5432/mathstart_dev',
        'MATHSTART_HTTP_SIGNING_KEY': secrets.token_urlsafe(48),
        'MATHSTART_PUBLIC_ORIGIN': public_origin(),
        'MATHSTART_RELEASE_ROOT': str(SERVING / 'releases'),
        'MATHSTART_PUBLIC_ARTIFACT_ROOT': str(SERVING / 'frontend'),
        'MATHSTART_PUBLIC_ARTIFACT_DIGESTS': '{}'}
    save(SECRETS, {'passwords': passwords})
    save(PRIVATE, values)
    save(SCHEMA, {**values,
        'MATHSTART_DATABASE_URL': 'postgresql+psycopg://local_schema:' + passwords['schema'] + '@db:5432/mathstart_dev',
        'MATHSTART_SCHEMA_SIGNING_KEY': secrets.token_urlsafe(48)})
    state = {'version': 1, 'schema_code': None, 'content_digest': None,
             'release': None, 'work': None}
    save(STATE, state)
    print('Own schema/runtime roles and private configuration created. No users or Content seeded.', flush=True)
    return state


def work_directory(state, key, slot='work'):
    if state.get(slot) and state[slot]['key'] == key:
        return Path(state[slot]['path'])
    work = RUNTIME_WORK / uuid.uuid4().hex
    work.mkdir(parents=True)
    logs = LOCAL / 'logs' / work.name
    logs.mkdir(parents=True)
    (work / 'logs').symlink_to(logs, target_is_directory=True)
    state[slot] = {'key': key, 'path': str(work)}
    if slot == 'work':
        state[slot].update(release='dev-' + work.name[:16], publisher=str(uuid.uuid4()))
    save(STATE, state)
    return work


def require_review(kind, path, digest, summary):
    directory = LOCAL / 'plans' / path.parent.name
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / path.name
    if not destination.exists():
        shutil.copyfile(path, destination)
    elif destination.read_bytes() != path.read_bytes():
        raise RuntimeError('Review copy changed; refusing overwrite')
    save(REVIEW, {'kind': kind, 'digest': digest,
        'path': str(destination.relative_to(ROOT)), 'summary': summary})
    print(json.dumps(read(REVIEW), ensure_ascii=False), flush=True)
    return 42


def pending_schema_work(state):
    return [slot for slot in ('work', 'schema_work') if state.get(slot)
            and (Path(state[slot]['path']) / 'schema-apply-pending.json').exists()]


def require_unchanged_migrations(state, current_migrations):
    applied = state.get('applied_migrations') or {}
    if any(current_migrations.get(name) != digest for name, digest in applied.items()):
        raise RuntimeError('Applied migration file changed or disappeared; history is never rewritten by update')


def prepare(args):
    from backend.release_migrate import code_digest as schema_code, plan_digest
    from backend.content.participant import digest as plan_hash
    state = configure()
    if pending_schema_work(state):
        raise RuntimeError('Prior schema apply requires operator review; do not rerun DDL')
    if state.get('schema_work') and REVIEW.exists() and schema_update_review(state):
        raise RuntimeError('A schema-update plan is pending; use dev.cmd schema-update')
    dependencies = dependency_digest()
    marker = ROOT / 'frontend/node_modules/.mathstart-lock'
    if not marker.exists() or marker.read_text() != dependencies:
        print('Installing frontend dependencies from package-lock inside the container.', flush=True)
        log = LOCAL / 'logs'
        log.mkdir(exist_ok=True)
        with team.installation_paths(LOCAL, PRIVATE, SECRETS, SERVING):
            team.run(['npm', '--prefix', 'frontend', 'ci', '--no-audit', '--no-fund', '--maxsockets=1'], 'npm-ci', timeout=900)
        marker.write_text(dependencies)
    else:
        print('Dependency locks unchanged; npm ci skipped.', flush=True)
    current_schema = schema_code()
    current_migrations = migration_files()
    applied = state.get('applied_migrations')
    require_unchanged_migrations(state, current_migrations)
    if state['schema_code'] == current_schema and applied is None:
        # Adoption of this metadata-only safeguard is safe only when the exact
        # previously checked schema code digest is still identical.
        state['applied_migrations'] = current_migrations
        save(STATE, state)
    content = content_digest()
    work = work_directory(state, current_schema + ':' + content)
    values = read(SCHEMA)
    with team.installation_paths(work, PRIVATE, SECRETS, SERVING):
        if state['schema_code'] is None:
            plan_path = work / 'schema.json'
            if not plan_path.exists():
                team.cli('backend.release_migrate', ['preview', '--profile', 'FRESH', '--plan-file', str(plan_path)], 'schema-preview', values)
            plan = read(plan_path)
            digest = plan_digest(plan)
            if datetime.now(timezone.utc) >= datetime.fromisoformat(plan['expires_at']):
                # No apply was attempted in this branch. Retain the old plan,
                # create a fresh preview, and require its new digest explicitly.
                state['work'] = None
                save(STATE, state)
                args.schema_digest = None
                print('Unapplied schema preview expired; retaining it and generating a new review plan.', flush=True)
                return prepare(args)
            if args.schema_digest != digest:
                return require_review('schema', plan_path, digest, {key: plan[key] for key in
                    ('profile', 'target_head', 'database', 'table_count', 'expires_at')})
            team.schema_apply(values, digest)
            state['schema_code'] = current_schema
            state['applied_migrations'] = current_migrations
            save(STATE, state)
            (work / 'schema-apply-pending.json').unlink()
        elif state['schema_code'] != current_schema:
            # Physical check only. Existing installations upgrade separately via schema-update.
            team.cli('backend.release_migrate', ['check'], 'schema-existing-check', values)
            state['schema_code'] = current_schema
            save(STATE, state)
            print('Schema code changed; existing physical schema checked compatible. No DDL required.', flush=True)
        else:
            print('Schema inputs unchanged; schema preparation skipped.', flush=True)
        dev_content = content_digest(dev=True)
        if state['content_digest'] == content or (
            not REVIEW.exists() and state.get('dev_content_digest') == dev_content
        ):
            status = json.loads(team.cli('backend.content.publish', ['status'], 'unchanged-status', values))
            if status['operation'] or not status['active'] or status['active']['release_id'] != state['release']:
                raise RuntimeError('Publication authority differs from saved completed installation; operator recovery required')
            print('Content/build inputs unchanged; prepare/build/publication skipped.', flush=True)
            state['dev_content_digest'] = dev_content
            save(STATE, state)
            REVIEW.unlink(missing_ok=True)
            return 0
        status = json.loads(team.cli('backend.content.publish', ['status'], 'before-content-status', values))
        if status['operation']:
            raise RuntimeError('Pending publication retained. Use reviewed normal status/recovery; no automatic domain replay')
        plan_path = work / 'publication.json'
        operation = state['work']
        if not plan_path.exists():
            dirty = git('status', '--porcelain', '--', 'curriculum', 'site_content', 'static', 'frontend', 'backend')
            if dirty:
                raise RuntimeError('Commit source/build input changes before explicit publication. Dirty files are preserved; ordinary dev/HMR remains available')
            # team.environment deliberately strips inherited MATHSTART_*.
            # Pass this build-only path explicitly; Router deletes its output
            # directory, so it must be below (never the root of) a volume.
            team.content({**values, 'MATHSTART_ROUTER_BUILD': str(ROOT / 'frontend/.cache/router-build')}, operation)
        plan = read(plan_path)
        digest = plan_hash(plan)
        if args.content_digest != digest:
            from collections import Counter
            summary = {'release': plan['release_id'], 'origin': plan['origin'], 'previous': plan['previous'],
                'changes_by_table': dict(Counter(row['table'] for row in plan['changes'])),
                'input_manifest_digest': plan['manifest_digest'], 'output_manifest_digest': plan['output_manifest_digest']}
            return require_review('content', plan_path, digest, summary)
        team.publish(values, operation, digest)
        state.update(content_digest=content, dev_content_digest=dev_content, release=operation['release'])
        save(STATE, state)
        REVIEW.unlink(missing_ok=True)
        print('Local environment prepared; credentials and existing DB rows retained.', flush=True)
    return 0


def schema_update_review(state):
    review = read(REVIEW)
    work = state.get('schema_work')
    expected = LOCAL / 'plans' / Path(work['path']).name / 'schema.json' if work else None
    return expected is not None and review['kind'] == 'schema' and ROOT / review['path'] == expected


def complete_schema_update(state, schema, work, migrations):
    state.update(schema_code=schema, applied_migrations=migrations)
    save(STATE, state)
    if REVIEW.exists() and schema_update_review(state):
        REVIEW.unlink()
    (work / 'schema-apply-pending.json').unlink()


def schema_update(args):
    """Upgrade the schema of a prepared local installation, separately from Content."""
    from backend.release_migrate import code_digest, plan_digest

    state = read(STATE)
    if not state.get('release') or not state.get('schema_code'):
        raise RuntimeError('Schema update requires an existing prepared installation')
    if pending_schema_work(state):
        raise RuntimeError('Prior schema apply is pending; use finish-acl with its reviewed digest')
    if REVIEW.exists() and not schema_update_review(state):
        raise RuntimeError('Complete the existing review before starting schema-update')
    schema = code_digest()
    migrations = migration_files()
    require_unchanged_migrations(state, migrations)
    values = read(SCHEMA)
    if state['schema_code'] == schema:
        with team.installation_paths(LOCAL, PRIVATE, SECRETS, SERVING):
            print(team.cli('backend.release_migrate', ['check'], 'schema-existing-check', values))
        return 0
    if REVIEW.exists() and state['schema_work']['key'] != schema:
        # A prior unapplied plan remains in its work directory and review copy.
        REVIEW.unlink()
    work = work_directory(state, schema, 'schema_work')
    path = work / 'schema.json'
    if path.exists() and datetime.now(timezone.utc) >= datetime.fromisoformat(read(path)['expires_at']):
        if REVIEW.exists() and schema_update_review(state):
            REVIEW.unlink()
        state.pop('schema_work')
        work = work_directory(state, schema, 'schema_work')
        path = work / 'schema.json'
    applied = tuple(Path(name).name for name in state.get('applied_migrations', {}))
    profile = next((f'TARGET_{number}' for number in ('0012', '0011', '0010', '0009', '0008', '0007', '0006', '0005', '0004')
                    if any(name.startswith(f'v01_{number}_') for name in applied)), 'TARGET_0003')
    with team.installation_paths(work, PRIVATE, SECRETS, SERVING):
        if not path.exists():
            team.cli('backend.release_migrate', ['preview', '--profile', profile,
                     '--plan-file', str(path)], 'schema-preview', values)
        plan = read(path)
        digest = plan_digest(plan)
        if args.schema_digest != digest:
            return require_review('schema', path, digest, {key: plan[key] for key in
                ('profile', 'target_head', 'database', 'table_count', 'expires_at')})
        team.schema_apply(values, digest, profile=profile)
    complete_schema_update(state, schema, work, migrations)
    print('Schema and runtime ACL updated. Existing Content release retained.', flush=True)
    return 0


def finish_acl(args):
    from backend.release_migrate import code_digest

    state = read(STATE)
    pending = pending_schema_work(state)
    if not args.schema_digest or len(pending) != 1:
        raise RuntimeError('ACL completion requires the reviewed schema digest and one pending apply')
    slot, = pending
    upgrade = slot == 'schema_work'
    work = state[slot]
    schema = code_digest()
    if upgrade:
        if not state.get('release') or work['key'] != schema:
            raise RuntimeError('ACL completion requires the same installed release and unchanged schema inputs')
    elif state.get('release') or work['key'] != schema + ':' + content_digest():
        raise RuntimeError('Fresh ACL completion requires an unpublished installation and unchanged work inputs')
    path = Path(work['path']).resolve()
    if path.parent != RUNTIME_WORK.resolve():
        raise RuntimeError('ACL work does not belong to this installation')
    migrations = migration_files()
    require_unchanged_migrations(state, migrations)
    with team.installation_paths(path, PRIVATE, SECRETS, SERVING):
        team.finish_schema_privileges(read(SCHEMA), args.schema_digest,
                                      profile=read(path / 'schema.json')['profile'] if upgrade else 'FRESH')
    if upgrade:
        complete_schema_update(state, schema, path, migrations)
    else:
        state.update(schema_code=schema, applied_migrations=migrations)
        save(STATE, state)
        (path / 'schema-apply-pending.json').unlink()
    print('Schema checked and runtime ACL completed. No DDL or Content publication performed.', flush=True)
    return 0


def reconcile(args):
    from re import fullmatch
    from sqlalchemy import text
    from sqlalchemy.engine import make_url
    from backend.content.artifacts import verify_public_artifacts
    from backend.content.participant import digest
    from backend.infrastructure.database import DatabaseConfig, create_engine

    if not args.operation_id or not args.content_digest:
        raise RuntimeError('Reconcile requires an operation ID and the reviewed Content digest')
    state = read(STATE)
    operation = state['work']
    work = Path(operation['path']).resolve()
    content = content_digest()
    schema = state['schema_code']
    if (work.parent != RUNTIME_WORK or not schema
            or operation['key'] != schema + ':' + content
            or git('status', '--porcelain')):
        raise RuntimeError('Saved work does not match the current schema and Content inputs')
    if (work / 'schema-apply-pending.json').exists():
        raise RuntimeError('Schema apply is pending review')
    check_public_origin()
    plan_path = work / 'publication.json'
    plan = read(plan_path)
    pin = digest(plan)
    release = operation['release']
    runtime = read(PRIVATE)
    if (pin != args.content_digest or plan['release_id'] != release
            or plan['origin'] != runtime['MATHSTART_PUBLIC_ORIGIN']
            or json.loads(runtime['MATHSTART_PUBLIC_ARTIFACT_DIGESTS']).get(release) != plan['output_manifest_digest']):
        raise RuntimeError('Saved publication plan does not match the requested digest, release or origin')
    expected = dict(release=release, content_digest=content, dev_content_digest=content_digest(dev=True))
    if any(state.get(key) not in (None, value) for key, value in expected.items()):
        raise RuntimeError('Installer state conflicts with completed publication')
    recorded = all(state.get(key) == value for key, value in expected.items())
    if REVIEW.exists():
        review = read(REVIEW)
        copy = LOCAL / 'plans' / work.name / plan_path.name
        if ((review['kind'], review['digest'], review['path']) != ('content', pin, str(copy.relative_to(ROOT)))
                or copy.read_bytes() != plan_path.read_bytes()):
            raise RuntimeError('Saved Content review does not match the immutable plan')
    elif not recorded:
        raise RuntimeError('Missing Content review for an unreconciled installation')

    receipt = read(work / 'inputs' / release / 'receipt.json')
    installed_receipt = SERVING / 'releases' / release / 'receipt.json'
    # A reconcile implementation may be committed after this release was built.
    # Permit only installer/docs/test changes since the exact receipt source.
    source = receipt['source_sha']
    if (not fullmatch(r'[a-f0-9]{40}', source)
            or git('merge-base', source, 'HEAD') != source
            or git('diff', '--name-only', source, 'HEAD', '--', '.', ':!dev.ps1',
                   ':!scripts/container_dev.py', ':!docs/local-development.md',
                   ':!scripts/tests/test_container_reconcile.py')
            or installed_receipt.read_bytes() != (work / 'inputs' / release / 'receipt.json').read_bytes()
            or receipt['manifest_digest'] != plan['manifest_digest']
            or sha256((work / 'output' / 'output-manifest.json').read_bytes()).hexdigest()
            != plan['output_manifest_digest']):
        raise RuntimeError('Immutable receipt does not match the current source or reviewed manifest')
    verify_public_artifacts(work / 'inputs', release, plan['input_receipt_digest'],
                            work / 'output', plan['output_manifest_digest'], plan['origin'])
    verify_public_artifacts(SERVING / 'releases', release, plan['input_receipt_digest'],
                            SERVING / 'frontend' / release, plan['output_manifest_digest'], plan['origin'])

    url = make_url(read(SCHEMA)['MATHSTART_DATABASE_URL'])
    if (url.host, url.port, url.database, url.username) != ('db', 5432, 'mathstart_dev', 'local_schema'):
        raise RuntimeError('Schema connection does not point to this Compose installation')
    engine = create_engine(DatabaseConfig(url))
    try:
        with engine.begin() as connection:
            connection.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'))
            row = connection.execute(text("""
                SELECT j.phase, j.activation_status, j.db_committed, j.error_code, j.plan_digest,
                       j.release_id, j.manifest_digest, j.fence_generation,
                       a.operation_id, a.release_id, a.manifest_digest,
                       g.pending_operation_id, g.owner_id, g.lease_until, g.fence_generation,
                       a.fence_generation, j.plan,
                       EXISTS (SELECT 1 FROM target_publication_journal
                               WHERE phase NOT IN ('COMPLETE', 'FAILED_PRECOMMIT'))
                FROM target_publication_journal j
                JOIN target_publication_gate g USING (namespace)
                JOIN target_active_release a USING (namespace)
                WHERE j.namespace = 'public' AND j.id = CAST(:operation_id AS uuid)
            """), {'operation_id': args.operation_id}).one_or_none()
            manifest = plan['manifest_digest']
            if (row is None or tuple(row[:7]) != ('COMPLETE', 'APPLIED', True, None, pin, release, manifest)
                    or tuple(row[8:15]) != (args.operation_id, release, manifest, None, None, None, row[7])
                    or not 0 < row[15] <= row[7] or row[16] != plan or row[17]):
                raise RuntimeError('Publication journal, active release or gate does not match completed work')
            if not recorded:
                save(STATE, {**state, **expected})
            REVIEW.unlink(missing_ok=True)
    finally:
        engine.dispose()
    print(f'Reconciled completed publication {args.operation_id}: {release}.', flush=True)
    return 0


def ready():
    from backend.release_migrate import code_digest

    if not all(path.exists() for path in (STATE, PRIVATE, SCHEMA)):
        raise RuntimeError('Run dev.cmd prepare first')
    check_public_origin()
    state = read(STATE)
    if REVIEW.exists() or pending_schema_work(state):
        raise RuntimeError('A concrete plan still awaits review; complete prepare/update before start')
    if state.get('schema_code') != code_digest():
        raise RuntimeError('Schema preparation required; use dev.cmd update or schema-update before start')
    marker = ROOT / 'frontend/node_modules/.mathstart-lock'
    if not state.get('release') or not marker.exists() or marker.read_text() != dependency_digest():
        raise RuntimeError('Preparation/dependency update required; startup never installs dependencies or Content')
    print('Prepared local runtime found. No DDL/seed/publication performed.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'ready', 'serve', 'finish-acl', 'reconcile', 'schema-update'])
    parser.add_argument('--schema-digest')
    parser.add_argument('--content-digest')
    parser.add_argument('--operation-id', type=uuid.UUID)
    args = parser.parse_args()
    os.chdir(ROOT)
    try:
        if os.environ.get('MATHSTART_CONTAINER_DEV') != '1' or str(ROOT) != '/workspace':
            raise RuntimeError('Use the checkout dev.ps1 entry point; this command runs only in its dev container')
        if args.action == 'serve':
            ready()
            # The existing supervisor keeps the API private and strips private
            # MATHSTART values from its Vite child. Only the container bind differs.
            os.execv(sys.executable, [sys.executable, str(ROOT / 'scripts/dev_server.py'),
                '--container', '--env-file', str(PRIVATE)])
        elif args.action == 'ready':
            ready()
            return 0
        with exclusive():
            if args.action == 'reconcile':
                return reconcile(args)
            if args.action == 'finish-acl':
                check_public_origin()
                return finish_acl(args)
            if args.action == 'schema-update':
                check_public_origin()
                return schema_update(args)
            return prepare(args)
    except Exception as error:
        message = str(error) if type(error) is RuntimeError else type(error).__name__
        print('CONTAINER_DEV_STOPPED: ' + message + '; data/credentials/plans retained.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
