"""Read-only bank-mastery-v2. Long-term evidence and confidence remain owned by N012."""
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

import sqlalchemy as sa

from .models import attempt_binding, completion, event

POLICY = 'bank-mastery-v2'
SELF_REPORT = Fraction(3, 5)
CREDIT = {'independent': Fraction(1), 'hinted': Fraction(2, 3), 'revealed': Fraction(0),
          'unverified': Fraction(0), 'wrong': Fraction(0), 'open': Fraction(0)}


def displayed(ratio, places=2):
    """Round a nonnegative rational once, half up. Reserve 100 for exact full coverage."""
    if not 0 <= ratio <= 1:
        raise ValueError('Invalid coverage')
    scale = 100 * 10**places
    units = int(ratio * scale + Fraction(1, 2))
    return Decimal(min(units, scale - int(ratio < 1))).scaleb(-places)


def average(scores):
    values = list(scores)
    return displayed(sum(values, Fraction()) / len(values), 1) if values else None


def confirmed(session, owner, versions, *, credited_at=None):
    """Only accepted positive events paired with their validated same-skill mirror."""
    if not versions:
        return {}
    a, f, e = attempt_binding.c, completion.c, event.c
    query = (sa.select(a.version_id, f.skill_id, e.event_kind, f.payload, e.payload, f.completed_at)
        .select_from(attempt_binding.join(completion, f.attempt_id == a.attempt_id)
                     .join(event, sa.and_(e.attempt_id == f.attempt_id, e.skill_id == f.skill_id)))
        .where(a.user_id == owner, f.user_id == owner, e.user_id == owner,
               a.version_id.in_(versions), e.event_kind.in_(('CORRECT_FIRST_TRY', 'CORRECT_AFTER_HINT'))))
    evidence = {}
    for version_id, sid, kind, fact, source, at in session.execute(query):
        if fact.get('outcome') != 'CORRECT' or source.get('reveal_used') is not False:
            continue
        solo = kind == 'CORRECT_FIRST_TRY'
        hinted = kind == 'CORRECT_AFTER_HINT'
        if fact.get('independent_correct') is not solo or source.get('hint_used') is not hinted:
            continue
        key = version_id, sid
        if solo or key not in evidence:
            evidence[key] = 'independent' if solo else 'hinted'
            if credited_at is not None:
                credited_at[key] = at
    return evidence


@dataclass(frozen=True)
class Score:
    ratio: Fraction
    status: str
    assessed: bool


def score(outcomes, reported):
    if not outcomes:
        return None
    prior = SELF_REPORT if reported else Fraction()
    ratio = sum((prior if result == 'open' else CREDIT[result] for result in outcomes), Fraction()) / len(outcomes)
    assessed = any(result != 'open' for result in outcomes)
    if all(result == 'independent' for result in outcomes):
        status = 'MASTERED'
    elif any(result in ('wrong', 'revealed') for result in outcomes):
        status = 'WEAK'
    else:
        status = 'LEARNING' if assessed or reported else 'NOT_STARTED'
    return Score(ratio, status, assessed)


def primary_slots(tasks, evidence):
    """Deduplicate by immutable version before building any denominators."""
    grouped = {}
    for task in tasks:
        vid = task['version_id']
        for sid, role in task['skills'].items():
            if role != 'PRIMARY':
                continue
            if task['done']:
                result = evidence.get((vid, sid), 'revealed' if task['revealed'] else 'unverified')
            else:
                result = 'wrong' if task['wrong'] else 'open'
            grouped.setdefault(sid, {})[vid] = (task, result)
    return grouped


def project_bank(slots, rows, subjects, awards=None):
    skills, ratios, by_subject = [], [], {}
    for row in rows:
        entries = slots[row.id].values()
        value = score([result for _, result in entries], row.reported)
        trained = row.id in (awards or {})
        if trained:
            value = Score(Fraction(1), 'MASTERED', True)
        ratios.append(value.ratio)
        links = []
        subject_results = {}
        for task, result in entries:
            topic = task['topic']
            subject_id = topic['subject_id']
            subject_results.setdefault(subject_id, []).append(result)
            links.append(dict(subject=subjects[subject_id], title=topic['title'], url=task['url'],
                              primary=True, done=task['done'], result=result, help=task['help'],
                              points=displayed(CREDIT[result] / len(entries))))
        for subject_id, results in subject_results.items():
            by_subject.setdefault(subject_id, []).append(Fraction(1) if trained else score(results, row.reported).ratio)
        skills.append(dict(code=row.code, name=row.name, mastery=displayed(value.ratio), status=value.status,
                           reported=row.reported, assessed=value.assessed, available=not (
                               row.reported or row.finished or row.assessed or value.assessed), links=links))
    return dict(policy=POLICY, skills=skills, active_skill_count=len(skills), average_mastery=average(ratios),
                mastered_skill_count=sum(s['status'] == 'MASTERED' for s in skills),
                subjects=[dict(name=subjects[sid], average_mastery=average(values))
                          for sid, values in by_subject.items()])


def mastery_trend(slots, reports, credited_at, current, awards=None):
    """Reconstruct changes on today's PRIMARY slots, not the historical catalogue."""
    from collections import defaultdict
    from backend.infrastructure.http.transport import timestamp

    changes = defaultdict(list)
    outcomes = {}
    for sid, entries in slots.items():
        outcomes[sid] = dict.fromkeys(entries, 'open')
        if sid in reports:
            changes[reports[sid]].append((sid, None, None))
        for vid, (task, result) in entries.items():
            if result == 'open':
                continue
            first = task.get('first_check')
            if first is None:
                return None
            # A wrong or uncredited check earns zero. A later credit replaces it.
            changes[first].append((sid, vid, 'wrong'))
            credit_time = credited_at.get((vid, sid))
            if credit_time is not None:
                changes[credit_time].append((sid, vid, result))

    for sid, at in (awards or {}).items():
        changes[at].append((sid, None, 'training'))
    trained = set()
    reported = set()
    ratios = dict.fromkeys(slots, Fraction())
    points = []
    for at, batch in sorted(changes.items()):
        touched = set()
        for sid, vid, result in batch:
            touched.add(sid)
            if result == 'training':
                trained.add(sid)
            elif vid is None:
                reported.add(sid)
            else:
                outcomes[sid][vid] = result
        for sid in touched:
            ratios[sid] = Fraction(1) if sid in trained else score(outcomes[sid].values(), sid in reported).ratio
        value = average(ratios.values())
        # A first graded check may leave the displayed score unchanged. Keep this
        # observation for horizontal segments, without synthesising idle-day points.
        points.append(dict(at=timestamp(at), value=value))
    if (points and points[-1]['value'] != current) or (not points and current):
        return None
    return points
