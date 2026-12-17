"""Read the same published slots and finalizations as ordinary practice."""
from uuid import UUID

import sqlalchemy as sa

from backend.assessment.attempt_models import attempt, analysis_record, exposure
from backend.assessment.reads import assisted_rows, grade_practice, project
from backend.assessment.templates import retry_practice, matches_public_contract, TEMPLATES
from backend.content.lesson_context import lesson_context
from backend.knowledge.models import skill, skill_dependency
from backend.progress.models import state
from .rules import GRADES


def verdict(db, owner, vid, *, diagnostic=False):
    a, r = attempt.c, analysis_record.c
    # Check before reading the verdict. Finalization switches SUBMITTED to
    # COMPLETED atomically, so a commit between these reads cannot look empty.
    if diagnostic and db.scalar(sa.select(a.id).where(
            a.user_id == owner, a.version_id == UUID(vid), a.state == 'SUBMITTED').limit(1)):
        from backend.assessment.attempts import conflict
        raise conflict()
    row = db.execute(sa.select(r.result, r.progress_event, r.eligibility, a.id)
        .select_from(attempt.join(analysis_record, a.id == r.attempt_id))
        .where(a.user_id == owner, r.user_id == owner, a.version_id == UUID(vid), a.state == 'COMPLETED')
        .order_by(a.created_at, a.id).limit(1)).first()
    if not row:
        return None, None
    outcome = row.result['outcome']
    result = 'unsupported'
    if outcome in ('CORRECT', 'WRONG'):
        event = row.progress_event or {}
        result = 'help'
        if event.get('hint_used') is False and event.get('reveal_used') is False:
            if outcome == 'WRONG' or row.eligibility['independent']:
                result = outcome.lower()
    return result, str(row.id)


class Bank:
    def __init__(self, db, owner, catalogue, issued):
        grades = {g['id']: n for g in catalogue['grades'] for n in GRADES if g['slug'] == f'{n}-klass'}
        self.topics = {t['id']: t for t in catalogue['topics'] if t['grade_id'] in grades}
        self.sections = {s['id'] for s in catalogue['sections']}
        self.catalogue = catalogue
        tasks, _, _ = grade_practice(db, owner, self.topics, grade_id=None)
        nodes = {s.id: s for s in db.execute(sa.select(skill).where(skill.c.active))}
        self.graph = {s.code: set() for s in nodes.values()}
        for p, k in db.execute(sa.select(skill_dependency.c.prerequisite_id, skill_dependency.c.dependent_id)):
            if p in nodes and k in nodes:
                self.graph[nodes[k].code].add(nodes[p].code)
        self.scores = {nodes[r.skill_id].code: (r.mastery, r.confidence, r.status)
                       for r in db.execute(sa.select(state).where(state.c.user_id == owner)) if r.skill_id in nodes}
        from backend.progress.bank_mastery import confirmed
        credits = confirmed(db, owner, [t['version_id'] for t in tasks])
        self.credits = {}
        self.groups, self.pool, self.rows = {}, [], {}
        rows = {str(r.version_id): r for r in db.execute(assisted_rows())}
        seen = set(db.scalars(sa.select(exposure.c.version_id).where(exposure.c.user_id == owner)))
        from backend.assessment.models import version
        recent = set(db.scalars(sa.select(version.c.exercise_id).join(attempt, attempt.c.version_id == version.c.id)
                     .where(attempt.c.user_id == owner).order_by(attempt.c.created_at.desc(), attempt.c.id).limit(10)))
        for task in tasks:
            vid, topic = task['version_id'], task['topic']
            row = rows.get(vid)
            node = next((nodes.get(k) for k, role in task['skills'].items() if role == 'PRIMARY'), None)
            if not node or not row:
                continue
            grade = grades[topic['grade_id']]
            self.credits[vid] = credits.get((vid, node.id), 'unverified')
            data = dict(vid=vid, grade=grade, skill=node.code, name=node.name, topic=topic['id'],
                        title=topic['title'], independent=self.credits[vid] == 'independent', done=task['done'], code=row.code, version=row.version,
                        difficulty=row.difficulty, recent=row.id in recent)
            self.groups.setdefault((grade, node.code), []).append(data)
            if retry_practice(row.public_schema, row.version) and matches_public_contract(
                    TEMPLATES[row.schema_code], row.public_schema):
                self.rows[vid] = row
                if row.version_id not in seen and vid not in issued:
                    self.pool.append(data)

    def origin(self, t):
        page = self.topics[t['topic']]
        return dict(topic=t['topic'], section=page['section_id'], grade=t['grade'],
                    parent=lesson_context(self.catalogue, page)['lesson_section']['href'])

    def back(self, origin):
        if not origin:
            return '/materials'
        if origin['topic'] in self.topics:
            return self.topics[origin['topic']]['url']
        if origin['section'] in self.sections:
            return origin['parent']
        return '/materials?grade=%s-klass' % origin['grade']

    def exercise(self, db, vid):
        return project(db, [self.rows[vid]])[0] if vid in self.rows else None
