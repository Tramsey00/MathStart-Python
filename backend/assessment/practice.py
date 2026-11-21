"""The version-bound two-error policy, under the caller's Exposure lock."""
import sqlalchemy as sa

from backend.infrastructure.http import transport as wire
from backend.solution_analyzer.model import Verdict

from .attempt_models import analysis_record, attempt, exposure
from .models import validation
from .templates import PRACTICE_POLICY


def is_practice(version):
    return version.public_schema.get('practice_policy') == PRACTICE_POLICY


def successor(session, owner, version_id, previous_id):
    return session.execute(sa.select(attempt).where(
        attempt.c.user_id == owner, attempt.c.version_id == version_id,
        attempt.c.previous_attempt_id == previous_id,
    )).one_or_none()


def stored_practice(session, attempt_id):
    result = session.scalar(sa.select(analysis_record.c.result).where(analysis_record.c.attempt_id == attempt_id))
    if not isinstance(result, dict) or not isinstance(result.get('practice'), dict):
        raise wire.unavailable()
    return result['practice']


def inherited_practice(session, row):
    previous = stored_practice(session, row.previous_attempt_id) if row.previous_attempt_id else {}
    return {'wrong_count': previous.get('wrong_count', 0), 'hint': previous.get('hint'),
            'revealed': None, 'can_retry': False}


def revealed_content(session, version_id):
    private = session.execute(sa.select(validation.c.answer_key, validation.c.canonical_solution)
                              .where(validation.c.version_id == version_id)).one()
    return private.answer_key, private.canonical_solution


def finalize_practice(session, row, current_exposure, outcome, hint_text, completed_at):
    state = inherited_practice(session, row)
    state['can_retry'] = outcome != Verdict.CORRECT
    if outcome != Verdict.WRONG:
        return state

    state['wrong_count'] += 1
    exposure_row = exposure.update().where(
        exposure.c.user_id == row.user_id, exposure.c.version_id == row.version_id)
    if state['wrong_count'] == 1:
        if hint_text is None:
            raise wire.unavailable()
        session.execute(exposure_row.values(max_help_level=max(1, current_exposure.max_help_level)))
        state['hint'] = hint_text
    elif state['wrong_count'] == 2:
        answer, steps = revealed_content(session, row.version_id)
        if not isinstance(answer, str):
            raise wire.unavailable()
        session.execute(exposure_row.values(revealed_at=current_exposure.revealed_at or completed_at))
        state.update(revealed={'answer': answer, 'steps': steps}, can_retry=False)
    else:
        raise wire.unavailable()
    return state
