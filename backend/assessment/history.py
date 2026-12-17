"""Compact learner history backed by the pinned version and stored assessment decision."""
from datetime import datetime
from uuid import UUID

import sqlalchemy as sa

from backend.infrastructure.http import transport as wire
from backend.infrastructure.uow import UnitOfWork
from .attempt_models import action, analysis_record, attempt, exposure
from .attempts import timestamp
from .models import version


CURSOR_SALT = 'assessment.history.http-v1.cursor'
RESULT_FIELDS = ('outcome', 'safe_feedback', 'first_error_step_id', 'misconception_code', 'service_state')


def history_item(row):
    result = row.result
    decision = row.eligibility
    if row.state == 'COMPLETED' and (result is None or decision is None):
        raise wire.unavailable()

    feedback = (result.get('practice_feedback') or result.get('practice') or {}) if result else {}
    hint_recorded = bool(row.submitted_help or feedback.get('hint') or
                         (row.progress_event or {}).get('hint_used') or
                         (decision and decision['reason'] == 'HINT_EXPOSURE'))
    cutoff = row.completed_at or row.submitted_at
    solution_revealed = bool((decision and decision['reason'] == 'REVEAL_EXPOSURE') or
                             (row.revealed_at and cutoff and row.revealed_at <= cutoff))

    return {
        'id': str(row.id),
        'exercise_version': {'id': str(row.version_id), 'exercise_id': str(row.exercise_id),
                             'version': row.version, 'contract_version': row.version, 'status': row.version_status},
        'statement': row.statement,
        'state': row.state,
        'created_at': timestamp(row.created_at),
        'submitted_at': timestamp(row.submitted_at),
        'completed_at': timestamp(row.completed_at),
        'result': ({key: result[key] for key in RESULT_FIELDS}
                   | {'positive_credit_awarded': row.positive_credit_awarded}) if result is not None else None,
        'eligibility': decision,
        'hint_recorded': hint_recorded,
        'solution_revealed': solution_revealed,
    }


def history_query(owner):
    return (sa.select(
        attempt.c.id, attempt.c.version_id, attempt.c.state, attempt.c.created_at,
        attempt.c.submitted_at, attempt.c.completed_at, version.c.exercise_id, version.c.version,
        version.c.status.label('version_status'), version.c.statement,
        analysis_record.c.result, analysis_record.c.eligibility, analysis_record.c.positive_credit_awarded,
        analysis_record.c.progress_event, exposure.c.revealed_at,
        action.c.response[('data', 'exposure', 'max_help_level')].as_integer().label('submitted_help'),
    ).select_from(attempt)
      .join(version, version.c.id == attempt.c.version_id)
      .join(exposure, sa.and_(exposure.c.user_id == attempt.c.user_id,
                              exposure.c.version_id == attempt.c.version_id))
      .outerjoin(action, action.c.id == attempt.c.operation_id)
      .outerjoin(analysis_record, sa.and_(analysis_record.c.operation_id == attempt.c.operation_id,
                                          analysis_record.c.attempt_id == attempt.c.id,
                                          analysis_record.c.snapshot_digest == attempt.c.snapshot_digest))
      .where(attempt.c.user_id == owner))


def diagnostic_history(db, owner, items):
    from_items = {UUID(i['attempt']): UUID(i['vid']) for i in items if i.get('attempt')}
    rows = {}
    if from_items:
        query = history_query(owner).where(attempt.c.id.in_(from_items), attempt.c.state == 'COMPLETED')
        for row in db.execute(query):
            if from_items[row.id] == row.version_id:
                rows[str(row.id)] = history_item(row)
    missing = [UUID(i['vid']) for i in items if i.get('attempt') not in rows]
    statements = {}
    if missing:
        statements = {str(vid): text for vid, text in db.execute(
            sa.select(version.c.id, version.c.statement).where(version.c.id.in_(missing)))}
    return rows, statements


def list_attempt_history(attempts, identity, params):
    query = wire.singleton_query(params, {'cursor', 'page_size'})
    size = wire.page_size(query.get('page_size', '20'))
    with UnitOfWork(attempts.engine) as uow:
        session = uow.session
        session.connection(execution_options={'isolation_level': 'REPEATABLE READ'})
        owner = attempts.current(session, identity)
        scope = {'owner': owner, 'page_size': size}
        statement = history_query(owner)
        if 'cursor' in query:
            value = attempts.signer.loads(query['cursor'], CURSOR_SALT)
            try:
                if not isinstance(value, dict) or set(value) != {'scope', 'created_at', 'id'} or value['scope'] != scope:
                    raise ValueError()
                key = datetime.fromisoformat(value['created_at']), UUID(value['id'])
                if key[0].utcoffset() is None:
                    raise ValueError()
            except (KeyError, ValueError, TypeError, AttributeError):
                raise wire.invalid() from None
            statement = statement.where(sa.tuple_(attempt.c.created_at, attempt.c.id) < key)
        rows = session.execute(statement.order_by(attempt.c.created_at.desc(), attempt.c.id.desc()).limit(size + 1)).all()
        more = len(rows) > size
        rows = rows[:size]
        cursor = attempts.signer.dumps({'scope': scope, 'created_at': timestamp(rows[-1].created_at),
                                        'id': str(rows[-1].id)}, CURSOR_SALT) if more else None
        return [history_item(row) for row in rows], {'page_size': size, 'has_more': more, 'next_cursor': cursor}
