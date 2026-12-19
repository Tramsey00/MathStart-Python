"""Preview, import, publish or archive the reviewed exercise bank explicitly."""
import argparse
import hmac
import json
from pathlib import Path
import sys

import sqlalchemy as sa

from backend.infrastructure.database import DatabaseConfig, create_engine

from .bank import apply_bank, archive, publish_practice_slice
from .package import (
    BankError, PRACTICE_COORDINATE_COPY, PRACTICE_FORMULA_COPY, PRACTICE_TOPIC_SLICE, code_value, read_package,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    for action in ('preview', 'import', 'publish'):
        command = actions.add_parser(action)
        command.add_argument('--package', type=Path, required=True)
        if action == 'publish':
            command.add_argument('--fresh', action='store_true',
                                 help='Install grades-5-10-v1 without retiring an older edition')
        if action != 'preview':
            command.add_argument('--reviewed-sha256', required=True)
    command = actions.add_parser('archive')
    command.add_argument('exercise_code')
    command.add_argument('version', type=int)
    args = parser.parse_args(argv)
    engine = None
    try:
        receipt = {'action': args.action}
        if args.action != 'archive':
            rows, coverage, package_sha, archive_versions, scope = read_package(args.package, include_scope=True)
            if getattr(args, 'fresh', False):
                if scope != 'grades-5-10-v1':
                    raise BankError('--fresh requires grades-5-10-v1')
                # The edition guard still rejects conflicting published versions.
                archive_versions = []
            receipt.update(coverage=coverage, package_sha256=package_sha, archive=archive_versions)
            if scope:
                if args.action == 'import':
                    raise BankError('Practice slice imports and publishes in one reviewed transaction')
                receipt['publish'] = [{'code': row['code'], 'version': row['version']} for row in rows]
            if args.action != 'preview' and not hmac.compare_digest(package_sha, args.reviewed_sha256):
                raise BankError('Reviewed package SHA-256 does not match')
        if args.action != 'preview':
            engine = create_engine(DatabaseConfig.from_environment())
            if engine.dialect.name != 'postgresql':
                raise BankError('Assessment bank requires PostgreSQL')
            if args.action == 'archive':
                if not code_value(args.exercise_code) or not 1 <= args.version < 2**31:
                    raise BankError('Invalid exercise code or version')
                receipt.update(exercise_code=args.exercise_code, version=args.version,
                               changed=archive(engine, args.exercise_code, args.version))
            elif scope == 'grades-5-10-v1':
                from .edition import publish_edition
                receipt['changed'] = publish_edition(engine, rows, archive_versions)
            elif scope:
                receipt['changed'] = publish_practice_slice(
                    engine, rows, archive_versions, whole_topics=scope == PRACTICE_TOPIC_SLICE,
                    coordinate_copy={PRACTICE_COORDINATE_COPY: True, PRACTICE_FORMULA_COPY: False}.get(scope))
            else:
                receipt['changed'] = apply_bank(engine, rows, args.action, archive_versions=archive_versions)
    except BankError as error:
        print('ASSESSMENT_BANK_REFUSED: ' + str(error), file=sys.stderr)
        return 1
    except (sa.exc.SQLAlchemyError, OSError, ValueError, RecursionError) as error:
        print('ASSESSMENT_BANK_REFUSED_OR_UNCERTAIN: ' + type(error).__name__, file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
