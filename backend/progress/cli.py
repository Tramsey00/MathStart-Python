"""Explicit owner/skill replay and reviewed legacy import; never run at startup."""
import argparse
from hashlib import sha256
import json
import os
import sqlalchemy as sa
from pathlib import Path
from backend.infrastructure.database import DatabaseConfig, create_engine
from backend.infrastructure.uow import UnitOfWork
from .contracts import Delivery
from .service import ProgressService


def preview_bank(uow, owner, release_root, grade=None):
    from decimal import Decimal, ROUND_HALF_UP
    from backend.content.releases import active_release
    from backend.content.verified_release_cache import VerifiedReleaseStore
    from backend.knowledge.models import skill
    from .models import state
    from .reads import account_skill_summary, grade_summary

    uow.session.execute(sa.text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
    catalogue = active_release(uow, VerifiedReleaseStore(release_root), 'public').index['catalogue']
    if grade is None:
        data = account_skill_summary(uow.session, owner, catalogue)
    else:
        grade_id = next(g['id'] for g in catalogue['grades'] if g['slug'] == f'{grade}-klass')
        data = grade_summary(uow.session, owner, catalogue, grade_id)
    codes = [item['code'] for item in data['skills']]
    previous = uow.session.execute(sa.select(state.c.mastery, state.c.status)
        .join(skill, state.c.skill_id == skill.c.id)
        .where(state.c.user_id == owner, skill.c.code.in_(codes))).all()
    before = (sum((r.mastery for r in previous), Decimal()) / len(codes)).quantize(
        Decimal('0.1'), rounding=ROUND_HALF_UP) if codes else None
    result = {k: data[k] for k in ('policy', 'grade', 'average_mastery', 'mastered_skill_count',
                                    'active_skill_count', 'completed_count', 'task_count')}
    return dict(result, previous_average=before, previous_mastered=sum(r.status == 'MASTERED' for r in previous))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='action', required=True)
    preview = subs.add_parser('preview-bank', help='Read-only grade recalculation, no persistent changes')
    preview.add_argument('--user-id', type=int, required=True)
    preview.add_argument('--grade', type=int, choices=range(5, 11))
    replay = subs.add_parser('replay')
    replay.add_argument('--user-id', type=int, required=True)
    replay.add_argument('--skill-code', required=True)
    replay.add_argument('--policy', choices=['progress-v1','progress-v1.1'], default='progress-v1.1')
    replay.add_argument('--apply', action='store_true')
    legacy = subs.add_parser('import-legacy')
    legacy.add_argument('--file', type=Path, required=True)
    legacy.add_argument('--reviewed-sha256', required=True)
    args = parser.parse_args()
    engine = create_engine(DatabaseConfig.from_environment())
    try:
        with UnitOfWork(engine) as uow:
            service = ProgressService()
            if args.action == 'preview-bank':
                print(json.dumps(preview_bank(uow, args.user_id, os.environ['MATHSTART_RELEASE_ROOT'], args.grade), default=str))
            elif args.action == 'replay':
                result = service.replay(uow.session, args.user_id, args.skill_code, policy=args.policy)
                if args.apply:
                    if args.policy != 'progress-v1.1': raise ValueError('Legacy replay is read-only')
                    uow.commit()
                print(json.dumps(result, sort_keys=True))
            else:
                raw = args.file.read_bytes()
                if sha256(raw).hexdigest() != args.reviewed_sha256: raise ValueError('Reviewed input digest mismatch')
                from backend.infrastructure.json_input import decode_json
                data = decode_json(raw)
                service.import_legacy(uow.session, Delivery(events=data['events'], facts=data['facts']), data['authority'])
                uow.commit()
                print('IMPORTED: retained immutable legacy identities; exact numerical parity verified')
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
