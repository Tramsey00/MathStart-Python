"""The version-bound two-error policy, under the caller's Exposure lock."""
import sqlalchemy as sa

from backend.infrastructure.http import transport as wire
from backend.solution_analyzer.model import Verdict

from .attempt_models import action, analysis_record, attempt, exposure, hint
from .models import validation
from .package import digest, text_value
from .practice_flow_models import answer_check
from .practice_review import ReviewInput, evaluate_retry_review, substantive_document
from .templates import PRACTICE_FLOW, PRACTICE_POLICY, retry_practice


MANUAL_OPERATION = 'practice_answer_v5'
PILOT_EXACT_OPERATION = 'practice_answer_v3'
PILOT_RETRY_EXACT_OPERATION = 'practice_answer_v4'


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


def pilot_prepared_hint(session, row, current_exposure):
    bank = session.execute(sa.select(hint).where(
        hint.c.version_id == row.version_id, hint.c.level == 1)).one_or_none()
    if bank is None or not text_value(bank.text, 512) or digest({
            'version_id': str(row.version_id), 'level': 1, 'text': bank.text,
    }) != bank.reviewed_digest:
        return None
    if current_exposure.max_help_level < 1:
        session.execute(exposure.update().where(
            exposure.c.user_id == row.user_id, exposure.c.version_id == row.version_id).values(max_help_level=1))
    return bank.text


def pilot_wrong_count(session, owner, version_id):
    return session.scalar(sa.select(sa.func.count(sa.distinct(attempt.c.id))).select_from(
        answer_check.join(attempt, answer_check.c.attempt_id == attempt.c.id)
        .join(analysis_record, analysis_record.c.attempt_id == attempt.c.id)).where(
            answer_check.c.user_id == owner, answer_check.c.version_id == version_id,
            attempt.c.state == 'COMPLETED',
            analysis_record.c.result['outcome'].as_string() == Verdict.WRONG.value))


def pilot_author_solution(session, version_id):
    fields = ('checker_type', 'checker_version', 'answer_key', 'accepted_variants',
              'validation_spec', 'canonical_solution')
    private = session.execute(sa.select(validation).where(
        validation.c.version_id == version_id)).one_or_none()
    if private is None:
        return None
    answer, steps = private.answer_key, private.canonical_solution
    if (digest({field: private._mapping[field] for field in fields}) != private.digest
            or not text_value(answer, 512)
            or not isinstance(steps, list) or not steps
            or not all(text_value(step, 512) for step in steps)):
        return None
    material = {'answer': answer, 'steps': steps}
    if 'solution_figure' in private.validation_spec:
        material['figure'] = private.validation_spec['solution_figure']
    return material


def record_pilot_reveal(session, row, completed_at):
    session.execute(exposure.update().where(
        exposure.c.user_id == row.user_id, exposure.c.version_id == row.version_id,
        exposure.c.revealed_at.is_(None)).values(revealed_at=completed_at))


def finish_retry_wrong(session, row, v, current_exposure, completed_at):
    # The current WRONG is written by finalization after this call.
    previous_wrong = pilot_wrong_count(session, row.user_id, v.id)
    if current_exposure.revealed_at is not None or previous_wrong < 1:
        return {}
    with_solution = v.public_schema['practice_kind'] == 'ANSWER_AND_SOLUTION'
    document = row.draft['payload'].get('solution')
    missing_work = with_solution and not substantive_document(document)
    material = pilot_author_solution(session, v.id)
    if material is None:
        return {'hint': pilot_prepared_hint(session, row, current_exposure)}
    result = {}
    if missing_work:
        result['revealed_without_work'] = True
    elif with_solution:
        result['review'] = evaluate_retry_review(ReviewInput(v.statement, material['answer'], document))
    record_pilot_reveal(session, row, completed_at)
    return result


def finalize_pilot_feedback(session, row, v, current_exposure, completed_at):
    retry = retry_practice(v.public_schema, v.version)
    if not retry and (v.version != 3 or v.public_schema.get('practice_flow') != PRACTICE_FLOW):
        return None
    operation = session.scalar(sa.select(action.c.operation).where(action.c.id == row.operation_id))
    expected_operation = PILOT_RETRY_EXACT_OPERATION if retry else PILOT_EXACT_OPERATION
    if retry and operation == MANUAL_OPERATION and v.public_schema['practice_kind'] == 'ANSWER_AND_SOLUTION':
        if current_exposure.revealed_at is None and pilot_wrong_count(session, row.user_id, v.id):
            return {'manual_reveal': True} if pilot_author_solution(session, v.id) else {}
        return {}
    if operation != expected_operation:
        return None
    latest = session.scalar(sa.select(answer_check.c.attempt_id).where(
        answer_check.c.user_id == row.user_id, answer_check.c.version_id == v.id)
        .order_by(answer_check.c.answer_revision.desc()).limit(1))
    if latest != row.id:
        return None

    if retry:
        return finish_retry_wrong(session, row, v, current_exposure, completed_at)
    material = pilot_author_solution(session, v.id)
    if material is None:
        return {'hint': pilot_prepared_hint(session, row, current_exposure)}
    record_pilot_reveal(session, row, completed_at)
    return {'revealed': material}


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
