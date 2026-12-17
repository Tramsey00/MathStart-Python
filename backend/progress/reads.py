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


def skill_projection(row):
    return dict(skill_code=row.code, mastery=row.mastery if row.mastery is not None else Decimal('0.00'),
        confidence=row.confidence if row.confidence is not None else Decimal('0.00'),
        evidence_count=row.evidence_count or 0, status=row.status or 'NOT_STARTED',
        last_updated=stamp(row.last_updated), reducer_version='progress-v1.1', self_reported=row.reported)


def owner_state(owner):
    return sa.and_(state.c.user_id == owner, state.c.skill_id == skill.c.id)


def reported_event(owner):
    return sa.select(event.c.occurred_at).where(event.c.user_id == owner,
        event.c.skill_id == skill.c.id, event.c.event_kind == 'SELF_REPORTED_KNOWN')


def finished_skill(owner):
    return sa.exists(sa.select(completion.c.completion_id).where(
        completion.c.user_id == owner, completion.c.skill_id == skill.c.id))


def active_skills():
    return skill.c.active.is_(True)


def account_skill_summary(session, owner, catalogue, *, trend=False):
    from backend.models.baseline import StudentProfile

    grade_id = session.scalar(sa.select(StudentProfile.selected_grade_id).where(StudentProfile.user_id == owner))
    return grade_summary(session, owner, catalogue, grade_id, trend=trend)


def grade_summary(session, owner, catalogue, grade_id, *, trend=False):
    from backend.assessment.reads import grade_practice
    from .bank_mastery import confirmed, primary_slots, project_bank, mastery_trend

    grade = next((g for g in catalogue['grades'] if g['id'] == grade_id), None)
    grades = {g['id']: g['slug'].split('-')[0] for g in catalogue['grades']
              if grade and g['slug'].split('-')[0] in ('5','6','7','8','9','10')}
    topics = {t['id']: t for t in catalogue['topics'] if t['grade_id'] in grades}
    subjects = {s['id']: s['title'] for s in catalogue['subjects']}
    bank, recent, activity = grade_practice(session, owner, topics, grade_id=grade_id, trend=trend)
    credited_at = {} if trend else None
    evidence = confirmed(session, owner, [task['version_id'] for task in bank], credited_at=credited_at)
    grouped = {gid: [] for gid in grades}
    for task in bank:
        grouped[task['topic']['grade_id']].append(task)
    slots = {gid: primary_slots(items, evidence) for gid, items in grouped.items()}
    skill_ids = {sid for group in slots.values() for sid in group}
    flags = [finished_skill(owner).label('finished'), has_assessed_event(owner, skill.c.id).label('assessed')]
    if trend:
        # ix_progress_event_self_report guarantees at most one matching row per owner/skill.
        report = event.alias('report')
        source = skill.outerjoin(report, sa.and_(report.c.user_id == owner,
            report.c.skill_id == skill.c.id, report.c.event_kind == 'SELF_REPORTED_KNOWN'))
        flags.extend([report.c.event_id.is_not(None).label('reported'), report.c.occurred_at])
    else:
        source = skill
        flags.append(reported_event(owner).exists().label('reported'))
    rows = session.execute(sa.select(skill.c.id, skill.c.name, skill.c.code, *flags)
        .select_from(source).where(active_skills(), skill.c.id.in_(skill_ids)).order_by(skill.c.code)).all()
    if trend:
        reports = {r.id: r.occurred_at for r in rows if r.reported}

    from .training import achievements
    earned = achievements(session, owner)

    def project(gid):
        group = slots.get(gid, {})
        members = [r for r in rows if r.id in group]
        awards = {r.id: earned[int(grades[gid]), r.code] for r in members
                  if gid in grades and (int(grades[gid]), r.code) in earned}
        data = project_bank(group, members, subjects, awards)
        if trend:
            active = {r.id: group[r.id] for r in members}
            data['trend'] = mastery_trend(active, reports, credited_at, data['average_mastery'], awards)
        return data

    projection = project(grade_id)
    projection['other_grades'] = []
    for gid, number in grades.items():
        if gid != grade_id:
            other = project(gid)
            projection['other_grades'].append(dict(grade=number, average_mastery=other['average_mastery'],
                **({'trend': other['trend']} if trend else {})))
    tasks = grouped.get(grade_id, [])
    return dict(user_id=str(owner), grade_id=str(grade_id) if grade_id else None,
                grade=grade['slug'].split('-')[0] if grade else None, **projection,
                task_count=len(tasks), completed_count=sum(t['done'] for t in tasks),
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
        flags = [has_assessed_event(owner, skill.c.id).label('assessed'),
                 finished_skill(owner).label('completed')] if account else []
        statement = (sa.select(skill.c.id, skill.c.code, skill.c.name, state.c.mastery, state.c.confidence,
            state.c.evidence_count, state.c.status, state.c.last_updated,
            reported_event(owner).exists().label('reported'), *flags)
            .select_from(skill.outerjoin(state, owner_state(owner))).where(active_skills()).order_by(skill.c.code))
        if after: statement = statement.where(skill.c.code > after)
        rows = session.execute(statement.limit(size + 1)).all()
        keys = [row.code for row in rows]
        data = []
        for row in rows[:size]:
            projection = skill_projection(row)
            if account:
                available = not (row.reported or row.assessed or row.completed)
                projection = {'name': row.name, 'has_assessed_evidence': row.assessed,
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
        # Fetch only this page, including secondary skills in weighted averages.
        grouped = {}
        if rows:
            mappings = (sa.select(topic_skill.c.content_page_id, topic_skill.c.importance, topic_skill.c.role,
                        state.c.mastery, state.c.confidence, has_assessed_event(owner, skill.c.id).label('assessed'))
                .select_from(topic_skill.join(skill, skill.c.id == topic_skill.c.skill_id)
                             .outerjoin(state, owner_state(owner)))
                .where(topic_skill.c.content_page_id.in_([t['id'] for t in rows[:size]]), active_skills()))
            for mapping in session.execute(mappings):
                grouped.setdefault(mapping.content_page_id, []).append(mapping)
        for row in rows[:size]:
            members = grouped.get(row['id'], [])
            total = sum((m.importance for m in members), Decimal(0))
            def average(field):
                weighted = sum((m.importance * (getattr(m, field) or Decimal(0)) for m in members), Decimal(0))
                return (weighted / total).quantize(Decimal('.01'), rounding=ROUND_HALF_UP) if total else Decimal('0.00')
            primary = [m for m in members if m.role == 'PRIMARY']
            assessed = sum(m.assessed for m in primary)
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
