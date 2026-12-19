"""Assessment owns admission, reservations and publication. Provider owns no session."""
import asyncio
from time import monotonic
from datetime import timedelta
import json
import re

import httpx
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.knowledge.models import skill
from backend.models.baseline import User
from backend.llm.selectel import Settings, TARIFF, complete, upper_cost, usage
from backend.solution_analyzer.practice import VERSIONS, Rejected, messages, validate
from .ai_run import runs
from .attempt_models import analysis_record, attempt, exposure
from .models import content_page, exercise, exercise_skill, metadata, version
from .practice import pilot_author_solution, pilot_wrong_count
from .practice_review import document_text


# Installed only by the local Windows lesson server, never by the application factory.
local_debug = None


def debug_allowed(db, owner, settings):
    if local_debug is None or settings.debug_llm is not True:
        return False
    ids = settings.debug_user_ids
    selected = isinstance(ids, list) and all(type(i) is int and i > 0 for i in ids) and owner in ids
    name = settings.debug_username
    if not selected and not (isinstance(name, str) and name.strip()):
        return False
    active = db.scalar(sa.select(User.username).where(User.id == owner, User.is_active.is_(True)))
    return active is not None and (selected or active == name)


def context(db, vid, material):
    grade, subject = (metadata.tables['content_' + key] for key in ('grade', 'subject'))
    page = content_page.c
    row = db.execute(sa.select(grade.c.slug, subject.c.title.label('subject'), page.title,
        version.c.statement, version.c.version).where(version.c.id == vid, exercise.c.id == version.c.exercise_id,
        page.id == exercise.c.topic_id, grade.c.id == page.grade_id, subject.c.id == page.subject_id)).one()
    names = db.scalars(sa.select(skill.c.name).where(skill.c.id == exercise_skill.c.skill_id,
        exercise_skill.c.version_id == vid).order_by(skill.c.code)).all()
    number = int(row.slug.split('-')[0])
    if not names or not 5 <= number <= 10:
        raise ValueError
    return dict(grade=number, subject=row.subject, topic=row.title, skill=', '.join(names),
                task=dict(statement=row.statement, version=row.version, reference_solution='\n'.join(material['steps'])))


def metadata_for_run(settings):
    return dict(VERSIONS, tariff=TARIFF, provider='selectel', reasoning_mode=settings.reasoning_mode,
                max_tokens=settings.output_limit, temperature=settings.temperature, top_p=settings.top_p)


def reserve(db, settings, owner, vid, aid):
    # Serialize budget decisions across processes. Uncertain requests keep their full reservation.
    if not db.scalar(sa.text('SELECT pg_try_advisory_xact_lock(109017019)')):
        return False
    now = db.scalar(sa.select(sa.func.clock_timestamp()))
    spent, recent = db.execute(sa.select(sa.func.coalesce(sa.func.sum(runs.c.reserved_units), 0),
        sa.func.count().filter(runs.c.created_at > now - timedelta(minutes=1)))).one()
    ceiling = upper_cost(settings.input_limit, settings.output_limit)
    if spent + ceiling > settings.budget_rub * 10_000_000 or recent >= settings.requests_per_minute:
        return False
    return db.scalar(insert(runs).values(user_id=owner, version_id=vid, attempt_id=aid, created_at=now,
        status='reserved', model=settings.model, versions=metadata_for_run(settings),
        reserved_units=ceiling).on_conflict_do_nothing().returning(runs.c.attempt_id)) == aid


def analyze(engine, owner, vid, aid):
    settings = Settings.load()
    if not settings.ready():
        return
    with engine.begin() as db:
        payload = db.scalar(sa.select(attempt.c.draft).where(
            attempt.c.id == aid, attempt.c.version_id == vid, attempt.c.user_id == owner,
            attempt.c.state == 'COMPLETED', analysis_record.c.attempt_id == attempt.c.id,
            analysis_record.c.result['outcome'].as_string() == 'WRONG',
            analysis_record.c.result['practice_feedback']['manual_reveal'].as_boolean().is_(True),
            exposure.c.user_id == attempt.c.user_id, exposure.c.version_id == attempt.c.version_id,
            exposure.c.revealed_at.is_(None)))
        if not payload or pilot_wrong_count(db, owner, vid) < 2:
            return
        data = payload['payload']
        material = pilot_author_solution(db, vid)
        if not material or not data.get('solution'):
            return
        solution = document_text(data['solution'])
        info = context(db, vid, material)
        request = messages(info, solution, data['answer'], reasoning_mode=settings.reasoning_mode)
        if not request:
            return
        chat, types = request
        # Conservative UTF-8 byte upper estimate plus chat template allowance.
        if len(json.dumps(chat, ensure_ascii=False).encode()) + 512 > settings.input_limit:
            return
        trace = {} if debug_allowed(db, owner, settings) else None
        if not reserve(db, settings, owner, vid, aid):
            return
    fields = run_once(settings, chat, types, solution, material, data['answer'], info['task']['statement'], trace=trace)
    with engine.begin() as db:
        db.execute(runs.update().where(runs.c.attempt_id == aid).values(**fields))
    if trace is not None:
        try:
            local_debug(settings, trace, fields)
        except Exception:
            pass  # A local viewer failure cannot change the committed result.


def run_once(settings, chat, types, solution, material, answer, statement, *, trace=None):
    diagnostics = metadata_for_run(settings)
    fields = dict(versions=diagnostics)
    start = monotonic()
    try:
        try:
            response = asyncio.run(complete(settings, chat))
        finally:
            # Provider latency excludes the local mathematical check and database writes.
            fields['duration_ms'] = int((monotonic() - start) * 1000)
        reported = response.get('model')
        if isinstance(reported, str) and re.fullmatch(r'[A-Za-z0-9._/-]{1,128}', reported):
            fields['reported_model'] = reported
        try:
            fields.update(usage(response['usage']))
        except (KeyError, TypeError, ValueError, AttributeError):
            diagnostics['usage_error'] = True  # Full reservation remains in effect.
        else:
            completion, reasoning = fields['output_tokens'], fields['reasoning_tokens']
            diagnostics['completion_tokens'] = completion
            diagnostics['final_tokens'] = completion - reasoning if reasoning is not None else None
        choice, = response['choices']
        finish = choice.get('finish_reason')
        diagnostics['finish_reason'] = finish if finish in (
            'stop', 'length', 'content_filter', 'tool_calls', 'function_call', 'max_tokens', 'error', None
        ) else 'other'
        message = choice.get('message') or {}
        content = message.get('content')
        if trace is not None:
            trace['content'] = content
        if finish in ('length', 'max_tokens'):
            raise Rejected('generation_limit')
        if message.get('refusal') or finish == 'content_filter':
            raise Rejected('refused')
        if finish not in (None, 'stop'):
            raise Rejected('api_error')
        if content is None or (isinstance(content, str) and not content.strip()):
            raise Rejected('empty_content')
        if finish != 'stop' or diagnostics.get('usage_error'):
            raise Rejected('invalid_usage' if diagnostics.get('usage_error') else 'api_error')
        stages = trace.setdefault('stages', {}) if trace is not None else None
        review = validate(content, types, solution, material, answer, statement, stages=stages)
        status = 'unrecognized'
        if review:
            status = 'confirmed' if review.pop('independent') else 'model_feedback'
        fields.update(status=status, review=review)
    except Rejected as error:
        fields['status'] = error.status
        diagnostics['rejection_reason'] = error.reason
    except (TimeoutError, httpx.TimeoutException):
        fields['status'] = 'timeout'
    except httpx.HTTPStatusError as error:
        code = error.response.status_code
        diagnostics['http_status'] = code
        fields['status'] = {401: 'auth_error', 403: 'auth_error', 429: 'rate_limited'}.get(code, 'api_error')
    except httpx.HTTPError:
        fields['status'] = 'network_error'
    except (json.JSONDecodeError, UnicodeDecodeError):
        fields['status'] = 'invalid_json'
    except (KeyError, ValueError, TypeError, AttributeError):
        fields['status'] = 'api_error'
    except Exception:
        fields['status'] = 'internal_error'
    if fields['status'] not in ('confirmed', 'model_feedback'):
        diagnostics.setdefault('rejection_reason', fields['status'])
    return fields
