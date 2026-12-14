"""Read the pinned catalogue, active graph and only matching public bank metadata."""
from collections import defaultdict
from decimal import Decimal
from urllib.parse import urlencode

import sqlalchemy as sa

from backend.assessment.attempt_models import attempt, exposure
from backend.assessment.models import exercise, exercise_skill, version
from backend.assessment.reads import public_rows
from backend.assessment.templates import TEMPLATES
from backend.content.topic_skill_model import topic_skill, content_page
from backend.knowledge.vocabulary import LABELS
from backend.knowledge.models import skill, skill_dependency
from backend.progress.models import state
from .policy import Candidate

SUPPORTED = [code for code, t in TEMPLATES.items() if t.retry_flow or (
             not t.practice and not t.practice_kind and t.mode != 'SELF_CHECK')]


def graph(db, owner):
    nodes = db.execute(sa.select(skill.c.id, skill.c.code, skill.c.name, state.c.mastery, state.c.confidence)
        .outerjoin(state, sa.and_(skill.c.id == state.c.skill_id, state.c.user_id == owner))
        .where(skill.c.active)).all()
    codes = {r.id: r.code for r in nodes}
    names = {r.code: LABELS[r.code][0] if r.code in LABELS else r.name for r in nodes}
    scores = {r.code: (r.mastery or Decimal(0), r.confidence or Decimal(0)) for r in nodes}
    parents = {code: set() for code in names}
    for pre, dep in db.execute(sa.select(skill_dependency.c.prerequisite_id, skill_dependency.c.dependent_id)):
        if dep in codes and pre in codes:
            parents[codes[dep]].add(codes[pre])
    return names, scores, parents


def candidates(db, owner, topics, *, codes=None, primary=False, available=True):
    link, v, p = exercise_skill.c, version.c, content_page.c
    q = (public_rows().join(exercise_skill, link.version_id == v.id)
         .join(skill, skill.c.id == link.skill_id)
         .outerjoin(topic_skill, sa.and_(topic_skill.c.content_page_id == p.id,
                                         topic_skill.c.skill_id == link.skill_id))
         .with_only_columns(exercise.c.id, v.id.label('vid'), exercise.c.code, v.version, v.difficulty,
                            v.mode, link.role, topic_skill.c.importance, skill.c.code.label('skill'),
                            p.id.label('topic_id'), p.slug, v.schema_code)
         .where(skill.c.active, v.schema_code.in_(SUPPORTED), v.mode != 'SELF_CHECK'))
    if available:
        q = q.where(~sa.exists().where(exposure.c.user_id == owner, exposure.c.version_id == v.id,
                                        exposure.c.revealed_at.is_not(None)))
    if codes is not None:
        q = q.where(skill.c.code.in_(codes))
    if primary:
        q = q.where(link.role == 'PRIMARY')
    if len(topics) < 20:
        q = q.where(p.id.in_(topics))
    pools = defaultdict(list)
    for r in db.execute(q):
        if topics.get(r.topic_id, {}).get('slug') != r.slug or TEMPLATES[r.schema_code].mode != r.mode:
            continue
        pools[r.skill].append(Candidate(str(r.id), str(r.vid), r.code, r.version, r.difficulty, r.mode,
                                         r.role == 'PRIMARY', r.importance or Decimal(0)))
    return pools


def recent_ids(db, owner):
    q = (sa.select(version.c.exercise_id).join(attempt, attempt.c.version_id == version.c.id)
         .where(attempt.c.user_id == owner, attempt.c.state == 'COMPLETED')
         .order_by(attempt.c.completed_at.desc(), attempt.c.id.desc()).limit(10))
    return {str(pk) for pk in db.scalars(q)}


def return_route(catalogue, origin):
    topics = catalogue['topics']
    current = next((t for t in topics if (t['id'], t['slug']) == (origin['id'], origin['slug'])), None)
    if current and current['url'].startswith('/materials/') and not any(x in current['url'] for x in ('\\','?', '#')):
        return dict(topic=dict(id=current['id'], slug=current['slug']),
                    url=current['url'] + origin.get('anchor', ''), reason='ORIGIN')
    params = {}
    reason = 'CATALOGUE'
    for key in ('grade', 'subject', 'section'):
        row = next((r for r in catalogue[key + 's'] if r['id'] == origin[key + '_id']), None)
        if not row or not any(all(t[k + '_id'] == origin[k + '_id'] for k in (*params, key)) for t in topics):
            break
        params[key] = row['slug']
        if key == 'section':
            reason = 'PUBLISHED_PARENT'
    return dict(topic=None, url='/materials' + ('?' + urlencode(params) if params else ''), reason=reason)
