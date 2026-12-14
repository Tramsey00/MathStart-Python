"""Exercise read projection. No query joins or selects the validation table."""
from datetime import datetime, timedelta, timezone
import re
from uuid import UUID

import sqlalchemy as sa

from backend.content.topic_skill_model import content_page
from backend.infrastructure.http import transport as wire
from backend.knowledge.models import skill

from .models import exercise, exercise_skill, version
from .templates import DIFFICULTY_BANDS, TEMPLATES, matches_public_contract

CURSOR_SALT = 'assessment.topic-exercises.http-v1.cursor'
UUID_PATTERN = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')


def public_rows():
    e, v, p = exercise.c, version.c, content_page.c
    return sa.select(e.id, e.code, e.created_at, v.id.label('version_id'), v.version, v.mode,
                     v.difficulty, v.statement, v.schema_code, v.public_schema,
                     p.id.label('topic_id'), p.slug).select_from(
        exercise.join(version, v.exercise_id == e.id).join(content_page, e.topic_id == p.id)
    ).where(v.status == 'PUBLISHED', p.page_type == 'topic', p.is_published.is_(True))


def assisted_rows():
    schemas = [code for code, template in TEMPLATES.items()
               if template.practice_kind in ('ANSWER_ONLY', 'ANSWER_AND_SOLUTION')]
    return public_rows().where(version.c.mode == 'FINAL_ANSWER', version.c.schema_code.in_(schemas))


def assisted_topic_slugs(session, release):
    query = assisted_rows().with_only_columns(content_page.c.id, content_page.c.slug).distinct()
    published = set(session.execute(query).tuples())
    return sorted(topic['slug'] for topic in release.index['catalogue']['topics']
                  if (topic['id'], topic['slug']) in published)


def public_dto(row, codes):
    template = TEMPLATES.get(row.schema_code)
    if template is None or row.mode != template.mode or not codes:
        raise wire.unavailable()
    public_schema = row.public_schema
    if not matches_public_contract(template, public_schema):
        raise wire.unavailable()
    return {
        'id': str(row.id), 'code': row.code, 'topic': {'id': row.topic_id, 'slug': row.slug},
        'statement': row.statement, 'interaction_mode': row.mode, **public_schema,
        'difficulty': DIFFICULTY_BANDS[row.difficulty], 'difficulty_level': row.difficulty,
        'contract_version': row.version, 'version': row.version, 'skill_codes': codes,
        'exercise_version': {'id': str(row.version_id), 'exercise_id': str(row.id), 'version': row.version,
                             'contract_version': row.version, 'status': 'PUBLISHED'},
    }


def project(session, rows):
    if not rows:
        return []
    codes = {row.version_id: [] for row in rows}
    link, node = exercise_skill.c, skill.c
    for link_id, code in session.execute(sa.select(link.version_id, node.code)
        .join(skill, node.id == link.skill_id).where(link.version_id.in_(codes))
        .order_by(link.role, node.code)):
        codes[link_id].append(code)
    return [public_dto(row, codes[row.version_id]) for row in rows]


def get_exercise(session, public_release, raw_id, user_id):
    if not UUID_PATTERN.fullmatch(raw_id):
        raise wire.invalid()
    row = session.execute(public_rows().where(exercise.c.id == UUID(raw_id))).one_or_none()
    if row is None:
        raise wire.authentication_required() if user_id is None else wire.missing()
    if user_id is None and row.mode != 'SELF_CHECK':
        raise wire.authentication_required()
    try:
        topic = public_release().page(row.slug)
    except wire.APIError as error:
        if error.status == 404 and user_id is None:
            raise wire.authentication_required() from None
        raise
    if topic['id'] != row.topic_id or topic['page_type'] != 'topic':
        raise wire.unavailable()
    return project(session, [row])[0]


def list_exercises(session, page, params, signer, user_id):
    query = wire.singleton_query(params, {'page_size', 'cursor'})
    size = wire.page_size(query.get('page_size', '20'))
    scope = {'topic_id': page['id'], 'user_id': user_id, 'page_size': size}
    e = exercise.c
    statement = public_rows().where(e.topic_id == page['id'])
    if user_id is None:
        statement = statement.where(version.c.mode == 'SELF_CHECK')
    if 'cursor' in query:
        value = signer.loads(query['cursor'], CURSOR_SALT)
        try:
            if value['scope'] != scope or set(value) != {'scope', 'created_at', 'id'}:
                raise ValueError()
            key = datetime.fromisoformat(value['created_at']), UUID(value['id'])
            if key[0].utcoffset() is None:
                raise ValueError()
        except (AttributeError, KeyError, TypeError, ValueError):
            raise wire.invalid() from None
        statement = statement.where(sa.tuple_(e.created_at, e.id) > key)
    rows = session.execute(statement.order_by(e.created_at, e.id).limit(size + 1)).all()
    more = len(rows) > size
    rows = rows[:size]
    next_cursor = None
    if more:
        last = rows[-1]
        next_cursor = signer.dumps({'scope': scope, 'created_at': wire.timestamp(last.created_at),
                                    'id': str(last.id)}, CURSOR_SALT)
    return project(session, rows), {'page_size': size, 'has_more': more, 'next_cursor': next_cursor}


def grade_practice(session, owner, topics, *, grade_id, trend=False):
    """Only public links and the owner's finalized results, pinned to current versions."""
    from .attempt_models import attempt, analysis_record, exposure
    rows = session.execute(assisted_rows().with_only_columns(
        exercise.c.id, version.c.id.label('vid'), content_page.c.id.label('tid'),
        content_page.c.slug, exercise_skill.c.skill_id, exercise_skill.c.role)
        .join(exercise_skill, exercise_skill.c.version_id == version.c.id)
        .where(content_page.c.id.in_(topics)).order_by(exercise.c.created_at, exercise.c.id))
    tasks = {}
    for row in rows:
        topic = topics[row.tid]
        if topic['slug'] != row.slug:
            continue
        task = tasks.setdefault(row.vid, dict(topic=topic, url=topic['url'] + '#practice-exercise-' + str(row.id),
                                              version_id=str(row.vid), skills={}, done=False,
                                              wrong=False, revealed=False, help='none'))
        task['skills'][row.skill_id] = row.role
    bank = tasks
    tasks = {vid: t for vid, t in bank.items() if t['topic']['grade_id'] == grade_id}
    # Exposure survives retries. It limits a future attempt, never revokes earlier credit.
    for vid, level, revealed in session.execute(sa.select(
            exposure.c.version_id, exposure.c.max_help_level, exposure.c.revealed_at
    ).where(exposure.c.user_id == owner, exposure.c.version_id.in_(tasks))):
        tasks[vid]['help'] = 'reveal' if revealed else 'hint' if level else 'none'
    recent = []
    # Bound history reads even when a learner has retried a task many times.
    outcome = analysis_record.c.result['outcome'].as_string()
    results = (sa.select(attempt.c.version_id, attempt.c.completed_at, outcome.label('outcome'),
                         analysis_record.c.eligibility)
        .select_from(attempt.join(analysis_record, analysis_record.c.attempt_id == attempt.c.id))
        .where(attempt.c.user_id == owner, analysis_record.c.user_id == owner,
               attempt.c.state == 'COMPLETED'))
    # One grouped read across the other grades. No per-attempt history is returned.
    others = bank.keys() - tasks.keys()
    if others:
        graded = results.where(attempt.c.version_id.in_(others), outcome.in_(('CORRECT', 'WRONG'))).subquery()
        vid_col, verdict_col = graded.c.version_id, graded.c.outcome
        for vid, verdict, at in session.execute(sa.select(
                vid_col, verdict_col, sa.func.min(graded.c.completed_at)).group_by(vid_col, verdict_col)):
            task = bank[vid]
            task['done' if verdict == 'CORRECT' else 'wrong'] = True
            if trend:
                task['first_check'] = min(at, task.get('first_check', at))
    results = results.where(attempt.c.version_id.in_(tasks))
    # Keep one bucket for older work. Retries count as checks, never extra tasks.
    msk = timezone(timedelta(hours=3))
    today = datetime.now(msk).date()
    days = {(today - timedelta(days=i)).isoformat(): 0 for i in range(6, -1, -1)}
    start = datetime.combine(today - timedelta(days=6), datetime.min.time(), msk)
    day = sa.case((attempt.c.completed_at >= start,
                   sa.cast(sa.func.timezone('Europe/Moscow', attempt.c.completed_at), sa.Date)))
    reason = analysis_record.c.eligibility['reason'].as_string()
    independent = analysis_record.c.eligibility['independent'].as_boolean()
    totals = dict(independent=0, hinted=0, revealed=0, repeated=0, wrong=0, ungraded=0)
    checks = results.with_only_columns(attempt.c.version_id, outcome.label('verdict'), reason.label('reason'),
                                       independent.label('solo'), day.label('day')).subquery()
    grouped = sa.select(*checks.c, sa.func.count()).group_by(*checks.c)
    if trend:
        # A first graded answer replaces the provisional self-report on this slot.
        first = results.with_only_columns(attempt.c.version_id, sa.func.min(attempt.c.completed_at))
        for vid, at in session.execute(first.where(outcome.in_(('CORRECT', 'WRONG'))).group_by(attempt.c.version_id)):
            tasks[vid]['first_check'] = at
    for vid, verdict, why, solo, date, count in session.execute(grouped):
        if date and date.isoformat() in days:
            days[date.isoformat()] += count
        if verdict == 'CORRECT':
            tasks[vid]['done'] = True
            if why == 'REVEAL_EXPOSURE':
                tasks[vid]['revealed'] = True
            category = ('independent' if solo else 'hinted' if why == 'HINT_EXPOSURE' else
                        'revealed' if why == 'REVEAL_EXPOSURE' else 'repeated')
        else:
            if verdict == 'WRONG':
                tasks[vid]['wrong'] = True
            category = 'wrong' if verdict == 'WRONG' else 'ungraded'
        totals[category] += count
    for row in session.execute(results.order_by(attempt.c.completed_at.desc(), attempt.c.id.desc()).limit(4)):
        task = tasks[row.version_id]
        recent.append(dict(title=task['topic']['title'], url=task['url'],
                           at=wire.timestamp(row.completed_at), outcome=row.outcome,
                           reason=row.eligibility['reason'], independent=row.eligibility['independent']))
    week = [dict(date=date, count=count) for date, count in days.items()]
    return list(bank.values()), recent, dict(results=totals, week=week)
