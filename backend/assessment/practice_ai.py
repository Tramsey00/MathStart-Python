"""Assessment owns admission, reservations and publication. Provider owns no session."""
import asyncio
from datetime import timedelta
import json
import re
from time import monotonic

import httpx
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.knowledge.models import skill
from backend.llm.selectel import Settings, TARIFF, complete, usage
from backend.solution_analyzer.practice import VERSIONS, messages, validate
from .ai_run import runs
from .attempt_models import analysis_record, attempt, exposure
from .models import content_page, exercise, exercise_skill, metadata, version
from .practice import pilot_author_solution, pilot_wrong_count
from .practice_review import document_text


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


def reserve(db, settings, owner, vid, aid):
    # Serialize budget decisions across processes. Uncertain requests keep their full reservation.
    if not db.scalar(sa.text('SELECT pg_try_advisory_xact_lock(109017019)')):
        return False
    now = db.scalar(sa.select(sa.func.clock_timestamp()))
    spent, recent = db.execute(sa.select(sa.func.coalesce(sa.func.sum(runs.c.reserved_units), 0),
        sa.func.count().filter(runs.c.created_at > now - timedelta(minutes=1)))).one()
    ceiling = settings.input_limit * 204 + settings.output_limit * 816
    if spent + ceiling > settings.budget_rub * 10_000_000 or recent >= settings.requests_per_minute:
        return False
    return db.scalar(insert(runs).values(user_id=owner, version_id=vid, attempt_id=aid, created_at=now,
        status='reserved', model=settings.model, versions=dict(VERSIONS, tariff=TARIFF, provider='selectel'),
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
        request = messages(info, solution, data['answer'])
        if not request:
            return
        chat, types = request
        # Conservative UTF-8 byte upper estimate plus chat template allowance.
        if len(json.dumps(chat, ensure_ascii=False).encode()) + 512 > settings.input_limit:
            return
        if not reserve(db, settings, owner, vid, aid):
            return
    start = monotonic()
    fields = {}
    try:
        response = asyncio.run(complete(settings, chat))
        fields.update(usage(response['usage']))
        reported = response.get('model')
        if isinstance(reported, str) and re.fullmatch(r'[A-Za-z0-9._/-]{1,128}', reported):
            fields['reported_model'] = reported
        choice, = response['choices']
        if choice['finish_reason'] != 'stop':
            raise ValueError
        review = validate(choice['message']['content'], types, solution, material, data['answer'], info['task']['statement'])
        status = 'unrecognized'
        if review:
            status = 'confirmed' if review.pop('independent') else 'model_feedback'
        fields.update(status=status, review=review)
    except (TimeoutError, httpx.TimeoutException):
        fields['status'] = 'timeout'
    except httpx.HTTPError:
        fields['status'] = 'unavailable'
    except Exception:
        fields['status'] = 'invalid'
    with engine.begin() as db:
        db.execute(runs.update().where(runs.c.attempt_id == aid).values(
            **fields, duration_ms=int((monotonic() - start) * 1000)))
