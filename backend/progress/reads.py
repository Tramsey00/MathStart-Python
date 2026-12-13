"""Owner-scoped projections; reads never initialize state or write evidence."""
from decimal import Decimal, ROUND_HALF_UP
import sqlalchemy as sa
from backend.knowledge.models import skill
from backend.content.topic_skill_model import topic_skill
from backend.infrastructure.http import transport as wire
from .models import event, state, completion
from ._r03_v1 import ASSESSED_KINDS


def stamp(value):
    return wire.timestamp(value).replace('+00:00', 'Z') if value else None


def has_assessed_event(owner, sid):
    return sa.exists(sa.select(event.c.event_id).where(
        event.c.user_id == owner, event.c.skill_id == sid, event.c.event_kind.in_(ASSESSED_KINDS)))


def skill_projection(session, owner, sid, code):
    row = session.execute(sa.select(state).where(state.c.user_id == owner, state.c.skill_id == sid)).first()
    reported = session.scalar(sa.select(sa.exists(sa.select(event.c.event_id).where(
        event.c.user_id == owner, event.c.skill_id == sid, event.c.event_kind == 'SELF_REPORTED_KNOWN'))))
    return dict(skill_code=code, mastery=row.mastery if row else Decimal('0.00'),
        confidence=row.confidence if row else Decimal('0.00'), evidence_count=row.evidence_count if row else 0,
        status=row.status if row else 'NOT_STARTED', last_updated=stamp(row.last_updated) if row else None,
        reducer_version='progress-v1.1', self_reported=bool(reported))


def active_skills():
    return skill.c.active.is_(True)


def account_skill_summary(session, owner, catalogue):
    from backend.models.baseline import StudentProfile
    from backend.assessment.reads import grade_practice

    grade_id = session.scalar(sa.select(StudentProfile.selected_grade_id).where(StudentProfile.user_id == owner))
    grade = next((g for g in catalogue['grades'] if g['id'] == grade_id), None)
    topics = {t['id']: t for t in catalogue['topics'] if grade and t['grade_id'] == grade_id}
    subjects = {s['id']: s['title'] for s in catalogue['subjects']}
    tasks, recent, activity = grade_practice(session, owner, topics)
    links = {}
    for task in tasks:
        topic = task['topic']
        for sid, role in task['skills'].items():
            links.setdefault(sid, []).append(dict(subject=subjects[topic['subject_id']], title=topic['title'],
                url=task['url'], primary=role == 'PRIMARY', done=task['done']))
    finished = sa.exists(sa.select(completion.c.completion_id).where(
        completion.c.user_id == owner, completion.c.skill_id == skill.c.id))
    reported = sa.exists(sa.select(event.c.event_id).where(event.c.user_id == owner,
        event.c.skill_id == skill.c.id, event.c.event_kind == 'SELF_REPORTED_KNOWN'))
    rows = session.execute(sa.select(skill.c.id, skill.c.name, skill.c.code, state.c.mastery, state.c.status,
        reported.label('reported'), finished.label('finished'), has_assessed_event(owner, skill.c.id).label('assessed'))
        .select_from(skill.outerjoin(state, sa.and_(state.c.skill_id == skill.c.id, state.c.user_id == owner)))
        .where(active_skills(), skill.c.id.in_(links)).order_by(skill.c.code))
    skills = [dict(code=r.code, name=r.name, mastery=r.mastery or Decimal(0), status=r.status or 'NOT_STARTED',
                   reported=r.reported, assessed=r.assessed, available=not (r.reported or r.finished or r.assessed),
                   links=links[r.id]) for r in rows]
    total = len(skills)
    average = (sum(s['mastery'] for s in skills) / total).quantize(
        Decimal('0.1'), rounding=ROUND_HALF_UP) if total else None
    return dict(user_id=str(owner), grade_id=str(grade_id) if grade_id else None,
                grade=grade['slug'].split('-')[0] if grade else None, active_skill_count=total,
                mastered_skill_count=sum(s['status'] == 'MASTERED' for s in skills), average_mastery=average,
                task_count=len(tasks), completed_count=sum(t['done'] for t in tasks), skills=skills,
                recent=recent, activity=activity)


def list_progress(session, owner, kind, params, signer, *, topic_catalogue=None):
    account = kind.startswith('account/')
    topics = kind.endswith('topics')
    query = wire.singleton_query(params, {'page_size', 'cursor', 'grade_id'} if account and topics
                                 else {'page_size', 'cursor'})
    size = wire.page_size(query.get('page_size', '20'))
    scope = {'owner': owner, 'kind': kind, 'page_size': size}
    grade_id = wire.identity(query['grade_id']) if 'grade_id' in query else None
    if grade_id is not None:
        scope['grade_id'] = grade_id
    salt = 'progress.reads.n012.v1'
    after = None
    if 'cursor' in query:
        value = signer.loads(query['cursor'], salt)
        if not isinstance(value, dict) or set(value) != {'scope', 'key'} or value['scope'] != scope or not isinstance(value['key'], str):
            raise wire.invalid()
        after = value['key']
    if kind in ('skills', 'account/skills'):
        statement = sa.select(skill.c.id, skill.c.code, skill.c.name).where(active_skills()).order_by(skill.c.code)
        if after: statement = statement.where(skill.c.code > after)
        rows = session.execute(statement.limit(size + 1)).all()
        keys = [row.code for row in rows]
        data = []
        for row in rows[:size]:
            projection = skill_projection(session, owner, row.id, row.code)
            if account:
                finished = sa.exists(sa.select(completion.c.completion_id).where(
                    completion.c.user_id == owner, completion.c.skill_id == row.id))
                assessed, completed = session.execute(sa.select(has_assessed_event(owner, row.id), finished)).one()
                available = not (projection['self_reported'] or assessed or completed)
                projection = {'name': row.name, 'has_assessed_evidence': assessed,
                              'self_report_available': available, 'progress': projection}
            data.append(projection)
    elif kind in ('events', 'completions'):
        if kind == 'completions':
            statement = sa.select(completion).where(completion.c.user_id == owner).order_by(completion.c.received_at, completion.c.completion_id)
            if after:
                try:
                    time, cid = after.split('|', 1)
                    from uuid import UUID
                    from .service import instant
                    statement = statement.where(sa.tuple_(completion.c.received_at, completion.c.completion_id) > (instant(time), UUID(cid)))
                except (ValueError, TypeError): raise wire.invalid() from None
            rows = session.execute(statement.limit(size + 1)).all()
            keys = [stamp(row.received_at) + '|' + str(row.completion_id) for row in rows]
            data = [{k: row.payload[k] for k in ('completion_id','attempt_id','outcome','independent_correct','completed_at','policy_version')}
                    | {'skill_code': row.payload['skill_id']} for row in rows[:size]]
            more = len(rows) > size
            cursor = signer.dumps({'scope': scope, 'key': keys[size - 1]}, salt) if more else None
            return data, {'next_cursor': cursor, 'has_more': more, 'page_size': size}
        # Stable ingestion order; the immutable event's mathematical order remains occurred_at/event_id/policy.
        statement = sa.select(event).where(event.c.user_id == owner).order_by(event.c.received_at, event.c.event_id)
        if after:
            try:
                time, eid = after.split('|', 1)
                from .service import instant
                statement = statement.where(sa.tuple_(event.c.received_at, event.c.event_id) > (instant(time), eid))
            except (ValueError, TypeError): raise wire.invalid() from None
        rows = session.execute(statement.limit(size + 1)).all()
        keys = [stamp(row.received_at) + '|' + row.event_id for row in rows]
        data = [dict(event_id=row.event_id, skill_code=row.payload['skill_id'], event_kind=row.event_kind,
            occurred_at=row.payload['occurred_at'], attempt_id=row.attempt_id,
            evidence_ref=row.evidence_ref or 'self-report', policy_version=row.policy_version) for row in rows[:size]]
    elif kind in ('topics', 'account/topics'):
        if topic_catalogue is None: raise wire.unavailable()
        # The pinned Content edition owns public topic identity, not mutable source rows.
        if not account:
            linked = set(session.scalars(sa.select(topic_skill.c.content_page_id).join(skill,
                skill.c.id == topic_skill.c.skill_id).where(skill.c.active.is_(True))))
            topic_catalogue = (row for row in topic_catalogue if row['id'] in linked)
        rows = sorted((row for row in topic_catalogue if (grade_id is None or row['grade_id'] == grade_id)
                       and (not after or row['slug'] > after)), key=lambda row: row['slug'])[:size + 1]
        keys = [row['slug'] for row in rows]
        data = []
        for row in rows[:size]:
            mappings = session.execute(sa.select(topic_skill, skill.c.code).join(skill, skill.c.id == topic_skill.c.skill_id)
                .where(topic_skill.c.content_page_id == row['id'], skill.c.active.is_(True))).all()
            weighted = [(m, skill_projection(session, owner, m.skill_id, m.code)) for m in mappings]
            total = sum((m.importance for m, _ in weighted), Decimal(0))
            def average(field):
                return (sum((m.importance * p[field] for m, p in weighted), Decimal(0)) / total).quantize(
                    Decimal('.01'), rounding=ROUND_HALF_UP) if total else Decimal('0.00')
            primary = [m for m in mappings if m.role == 'PRIMARY']
            assessed = sum(bool(session.scalar(sa.select(has_assessed_event(owner, m.skill_id)))) for m in primary)
            projection = dict(topic={'id': row['id'], 'slug': row['slug']}, mastery=average('mastery'),
                              confidence=average('confidence'), assessed_skill_count=assessed,
                              total_skill_count=len(primary))
            if account:
                projection = {'title': row['title'], 'url': row['url'], 'progress': projection}
            data.append(projection)
    else: raise wire.invalid()
    more = len(rows) > size
    cursor = signer.dumps({'scope': scope, 'key': keys[size - 1]}, salt) if more else None
    return data, {'next_cursor': cursor, 'has_more': more, 'page_size': size}
