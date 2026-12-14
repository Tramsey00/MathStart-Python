"""Assessment provenance for guided exercises. Never accept a client verdict."""
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.models.baseline import metadata, User
from .attempt_models import attempt, exposure, analysis_record
from .attempts import conflict
from .models import version

work_item = sa.Table('assessment_guided_work', metadata,
    sa.Column('id', sa.Uuid, primary_key=True),
    sa.Column('user_id', User.__table__.c.id.type, nullable=False),
    sa.Column('version_id', sa.Uuid, nullable=False),
    sa.Column('diagnostic', sa.Boolean, nullable=False),
    sa.Column('closed', sa.Boolean, nullable=False),
    sa.ForeignKeyConstraint(['user_id', 'version_id'], [exposure.c.user_id, exposure.c.version_id]),
    sa.UniqueConstraint('id', 'user_id', 'version_id'))

binding = sa.Table('assessment_guided_attempt', metadata,
    sa.Column('attempt_id', sa.Uuid, primary_key=True),
    sa.Column('item_id', sa.Uuid, nullable=False, index=True),
    sa.Column('user_id', User.__table__.c.id.type, nullable=False),
    sa.Column('version_id', sa.Uuid, nullable=False),
    sa.ForeignKeyConstraint(['item_id', 'user_id', 'version_id'],
                            [work_item.c.id, work_item.c.user_id, work_item.c.version_id]),
    sa.ForeignKeyConstraint(['attempt_id', 'user_id', 'version_id'],
                            [attempt.c.id, attempt.c.user_id, attempt.c.version_id]))


def bind(db, item, pk):
    db.execute(binding.insert().values(item_id=item.id, user_id=item.user_id,
                                       version_id=item.version_id, attempt_id=pk))


def reserve(db, owner, vid, diagnostic, staged):
    v = db.execute(sa.select(version.c.status).where(version.c.id == vid).with_for_update(read=True)).one()
    if v.status != 'PUBLISHED':
        raise conflict('VERSION_CONFLICT')
    db.execute(insert(exposure).values(user_id=owner, version_id=vid, max_help_level=0,
                                      positive_credit_used=False).on_conflict_do_nothing())
    revealed = db.scalar(sa.select(exposure.c.revealed_at).where(exposure.c.user_id == owner,
        exposure.c.version_id == vid).with_for_update())
    if revealed:
        raise conflict()
    item = db.execute(work_item.insert().values(id=uuid4(), user_id=owner, version_id=vid,
        diagnostic=diagnostic, closed=False).returning(*work_item.c)).one()
    if not staged:
        pk = uuid4()
        db.execute(attempt.insert().values(id=pk, user_id=owner, version_id=vid, revision=1,
            state='STARTED', draft={'payload': {}, 'steps': []}, created_at=sa.func.clock_timestamp()))
        bind(db, item, pk)
    return item.id


def lookup(db, owner, vid, item_id, *, lock=False):
    query = sa.select(work_item).where(work_item.c.id == item_id, work_item.c.user_id == owner,
                                        work_item.c.version_id == vid)
    row = db.execute(query.with_for_update() if lock else query).first()
    if not row or row.closed:
        raise conflict()
    return row


def context(db, pk):
    return db.execute(sa.select(work_item).join(binding, binding.c.item_id == work_item.c.id)
                      .where(binding.c.attempt_id == pk)).first()


def results(db, item_id):
    return db.execute(sa.select(attempt.c.id, attempt.c.state, analysis_record.c.result,
        analysis_record.c.eligibility).select_from(binding.join(attempt, attempt.c.id == binding.c.attempt_id)
        .outerjoin(analysis_record, analysis_record.c.attempt_id == attempt.c.id))
        .where(binding.c.item_id == item_id).order_by(attempt.c.created_at.desc(), attempt.c.id.desc())
        .limit(2)).all()[::-1]


def close(db, owner, vid, item_id):
    # Same lock order as submission and finalization.
    exposure_row = db.execute(sa.select(exposure).where(exposure.c.user_id == owner,
        exposure.c.version_id == vid).with_for_update()).one()
    lookup(db, owner, vid, item_id, lock=True)
    rows = results(db, item_id)
    if any(row.state == 'SUBMITTED' for row in rows):
        raise conflict()
    for row in rows:
        if row.state == 'STARTED':
            db.execute(attempt.update().where(attempt.c.id == row.id).values(
                state='ABANDONED', revision=attempt.c.revision + 1))
    db.execute(work_item.update().where(work_item.c.id == item_id).values(closed=True))
    return rows, exposure_row
