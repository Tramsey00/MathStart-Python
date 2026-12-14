from functools import cached_property
from uuid import UUID, uuid4

import sqlalchemy as sa

from backend.assessment import session_work
from backend.assessment.attempts import conflict, identifier, timestamp
from backend.assessment.models import version
from backend.assessment.reads import project, public_rows
from backend.assessment.templates import retry_practice
from backend.infrastructure.http import transport as wire
from backend.infrastructure.http.contracts import validate
from backend.infrastructure.uow import UnitOfWork
from backend.models.baseline import StudentProfile
from backend.users.service import receipt_digest, receipt_key
from . import policy
from .catalogue import candidates, graph, recent_ids, return_route
from .models import session, item, receipt


class Cycle:
    def __init__(self, db, owner, catalogue):
        self.db, self.owner, self.catalogue = db, owner, catalogue
        self.topics = {t['id']: t for t in catalogue['topics']}
        self.grade = db.scalar(sa.select(StudentProfile.selected_grade_id).where(StudentProfile.user_id == owner))

    @cached_property
    def snapshot(self):
        # On next, load only after any racing finalization released the exposure.
        return graph(self.db, self.owner)

    @property
    def names(self):
        return self.snapshot[0]

    @property
    def scores(self):
        return self.snapshot[1]

    @property
    def parents(self):
        return self.snapshot[2]

    def grade_topics(self, grade):
        return {k: t for k, t in self.topics.items() if grade and t['grade_id'] == grade}

    def active(self, kind):
        return self.db.scalar(sa.select(session.c.id).where(session.c.user_id == self.owner,
            session.c.kind == kind, session.c.reason.is_(None)))

    def options(self):
        pools = candidates(self.db, self.owner, self.grade_topics(self.grade), primary=True)
        available = {k for k, pool in pools.items() if policy.choose(pool, self.scores[k], set(), set(),
                     'TARGET', diagnostic=True)[0]}
        return dict(skill_codes=policy.itinerary(self.parents, available),
                    **{kind: str(pk) if (pk := self.active(kind)) else None for kind in ('diagnostics', 'practice')})

    def create(self, kind, body):
        if self.active(kind):
            raise conflict()
        values = dict(id=uuid4(), user_id=self.owner, kind=kind, policy=policy.VERSION, streak=[],
                      grade=self.grade, itinerary=[])
        if kind == 'diagnostics':
            codes = body['skill_codes']
            if not set(codes) <= self.names.keys():
                raise wire.invalid()
            values['itinerary'] = policy.itinerary(self.parents, codes)
        else:
            target, ref = body['target_skill_code'], body['origin_topic']
            origin = next((t for t in self.topics.values() if str(t['id']) == str(ref['id'])
                           and t['slug'] == ref['slug']), None)
            if not origin or target not in self.names:
                raise wire.invalid()
            links = candidates(self.db, self.owner, {origin['id']: origin}, codes=[target], available=False)
            if not links[target]:
                raise wire.invalid()
            exercises = {c.exercise for c in links[target]}
            source = body.get('origin_exercise_id', min(exercises))
            if source not in exercises:
                raise wire.invalid()
            anchor = '#practice-exercise-' + source
            values.update(target=target, origin={**origin, 'anchor': anchor}, grade=origin['grade_id'])
        row = self.db.execute(session.insert().values(**values).returning(*session.c)).one()
        self.select(row, [])
        return row.id

    def owned(self, kind, pk):
        row = self.db.execute(sa.select(session).where(session.c.id == pk, session.c.user_id == self.owner,
                                                        session.c.kind == kind)).first()
        if not row:
            raise wire.missing()
        return row

    def items(self, pk):
        return self.db.execute(sa.select(item).where(item.c.session_id == pk,
            item.c.user_id == self.owner).order_by(item.c.position)).all()

    def end(self, row, reason):
        self.db.execute(session.update().where(session.c.id == row.id).values(
            reason=reason, finished_at=sa.func.clock_timestamp()))

    def select(self, row, items):
        diagnostic = row.kind == 'diagnostics'
        if diagnostic:
            codes = [k for k in row.itinerary if k not in {i.skill for i in items}]
            reason = 'TARGET'
        else:
            code, reason = policy.focus(self.parents, self.scores, row.target)
            codes = [code] if code else []
        if not codes:
            return self.end(row, 'NO_CANDIDATE')
        topics = self.grade_topics(row.grade) if diagnostic else self.topics
        pools = candidates(self.db, self.owner, topics, codes=codes, primary=diagnostic)
        recent = recent_ids(self.db, self.owner)
        used = {i.selection['exercise'] for i in items}
        for code in codes:
            score = self.scores.get(code, (0, 0))
            chosen, why, ids = policy.choose(pools[code], score, recent, used, reason,
                diagnostic=diagnostic, deep=diagnostic or reason == 'LOW_CONFIDENCE_DIAGNOSTIC')
            if not chosen:
                continue
            vid = UUID(chosen.vid)
            v = self.db.execute(sa.select(version.c.public_schema, version.c.version)
                                .where(version.c.id == vid)).one()
            iid = session_work.reserve(self.db, self.owner, vid, diagnostic, retry_practice(v.public_schema, v.version))
            decision = dict(policy=row.policy, target=row.target or code, route=reason, reason=why,
                score=list(map(str, score)), candidates=ids, exercise=chosen.exercise, mode=chosen.mode, version=chosen.version,
                recent=sorted(recent), used=sorted(used), difficulty=chosen.difficulty)
            self.db.execute(item.insert().values(id=iid, session_id=row.id, user_id=self.owner, version_id=vid,
                position=len(items)+1, skill=code, selection=decision))
            return
        self.end(row, 'NO_CANDIDATE')

    def published(self, current):
        result = self.db.execute(public_rows().where(version.c.id == current.version_id)).first()
        return result if result and self.topics.get(result.topic_id, {}).get('slug') == result.slug else None

    def advance(self, row, action, body):
        if row.reason:
            if action == 'finish' and row.reason == body['reason']:
                return
            raise conflict()
        items = self.items(row.id)
        current = items[-1]
        if action == 'next' and str(current.id) != body['current_item_id']:
            raise conflict()
        rows, exposure = session_work.close(self.db, self.owner, current.version_id, current.id)
        completed = [r for r in rows if r.result]
        last = completed[-1] if completed else None
        archived = not self.published(current)
        if last:
            outcome = last.result['outcome']
            if exposure.revealed_at:
                outcome = 'REVEALED'
            elif exposure.max_help_level:
                outcome = 'HELP'
            elif outcome == 'CORRECT' and not last.eligibility['independent']:
                outcome = 'REPEAT'
        elif archived:
            outcome = 'ARCHIVED'
        elif action == 'finish' or body.get('action') == 'SKIP':
            outcome = 'SKIP'
        else:
            raise conflict()
        if last and body.get('action') == 'SKIP':
            raise conflict()
        self.db.execute(item.update().where(item.c.id == current.id).values(outcome=outcome))
        if action == 'finish' and body['reason'] == 'ABANDONED':
            return self.end(row, 'ABANDONED')
        reason = None
        if row.kind == 'practice':
            streak = policy.streak_after(row.streak if len(completed) == 1 else [], str(current.version_id),
                                         outcome == 'CORRECT')
            self.db.execute(session.update().where(session.c.id == row.id).values(streak=streak))
            reason = policy.practice_exit(len(items), streak, self.scores.get(row.target, (0, 0)))
        elif len(items) == 10:
            reason = 'LIMIT_REACHED'
        elif len(items) == len(row.itinerary):
            reason = 'SUCCESS'
        if action == 'finish' and body['reason'] != reason:
            raise conflict()
        if reason:
            self.end(row, reason)
        else:
            self.select(row, items)

    def view(self, row):
        items = self.items(row.id)
        current = items[-1] if items and not row.reason else None
        state = 'ACTIVE' if current else 'ABANDONED' if row.reason == 'ABANDONED' else 'COMPLETED'
        data = dict(id=str(row.id), state=state, item_count=len(items), policy_version=row.policy,
            current_item=None, exit_reason=row.reason, operation_id=None, created_at=timestamp(row.created_at),
            results=[dict(name=self.names.get(i.skill, i.skill), outcome=i.outcome) for i in items if i.outcome])
        if current:
            public = self.published(current)
            rows = session_work.results(self.db, current.id)
            last = rows[-1] if rows else None
            data['current_item'] = dict(id=str(current.id), position=current.position,
                name=self.names.get(current.skill, current.skill), attempt_id=str(last.id) if last else None,
                exercise=project(self.db, [public])[0] if public else None,
                answered=bool(last and last.result), pending=bool(last and last.state == 'SUBMITTED'))
        if row.kind == 'diagnostics':
            # Link an observed gap to its actual published source. One bounded read for the whole summary.
            missed = [i for i in items if i.outcome == 'WRONG']
            if row.reason and missed:
                public_query = public_rows()
                sources = self.db.execute(public_query.where(version.c.id.in_([i.version_id for i in missed]))
                    .with_only_columns(version.c.id, version.c.exercise_id, public_query.selected_columns.topic_id,
                                       public_query.selected_columns.slug))
                links = {vid: dict(exercise=str(eid), topic=str(tid), slug=slug)
                         for vid, eid, tid, slug in sources if self.topics.get(tid, {}).get('slug') == slug}
                for i, result in zip(items, data['results']):
                    if i.version_id in links and i.outcome == 'WRONG':
                        result['practice'] = dict(skill=i.skill, **links[i.version_id])
            data.update(skill_itinerary=row.itinerary, start_zero_available=True)
        else:
            origin = row.origin
            if origin['id'] in self.topics and origin.get('anchor'):
                active = candidates(self.db, self.owner, {origin['id']: origin}, codes=[row.target], available=False)
                if not any(origin['anchor'] == '#practice-exercise-' + c.exercise for c in active[row.target]):
                    origin = {**origin, 'anchor': ''}
            data.update(target_skill_code=row.target, origin_topic={k: row.origin[k] for k in ('id','slug')},
                return_route=return_route(self.catalogue, origin),
                selection_reason=items[-1].selection['reason'] if items and row.reason != 'NO_CANDIDATE'
                                 else 'NO_CANDIDATE', independent_correct_streak=len(row.streak))
        return data


def run(attempts, identity, config, raw_id, body, key, request_id):
    op = config['operation_id']
    action, kind = op.split('_')[:2]
    with UnitOfWork(attempts.engine) as uow:
        db = uow.session
        owner = attempts.current(db, identity)
        if action in ('get', 'options'):
            db.execute(sa.text('SELECT pg_advisory_xact_lock_shared(hashtextextended(:k,0))'),
                       {'k': f'adaptive:{owner}'})
        else:
            if not key or len(key) > 256 or any(c in key for c in '\r\n\0'):
                raise wire.invalid()
            db.execute(sa.text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'),
                       {'k': f'adaptive:{owner}'})
        if action == 'options':
            cycle = Cycle(db, owner, attempts.public_release(uow).index['catalogue'])
            return cycle.options()
        pk = identifier(raw_id) if raw_id else None
        if pk and not db.scalar(sa.select(session.c.id).where(session.c.id == pk, session.c.user_id == owner,
                                                               session.c.kind == kind)):
            raise wire.missing()
        if action != 'get':
            digest = receipt_digest(owner, op, config['path'].replace('{id}', str(pk)), body)
            key_hash = receipt_key(key)
            saved = db.execute(sa.select(receipt).where(receipt.c.user_id == owner,
                receipt.c.operation == op, receipt.c.key_digest == key_hash)).first()
            if saved:
                if saved.digest != digest:
                    raise conflict('IDEMPOTENCY_CONFLICT')
                return saved.response
        cycle = Cycle(db, owner, attempts.public_release(uow).index['catalogue'])
        if action == 'create':
            pk = cycle.create(kind, body)
        elif action != 'get':
            cycle.advance(cycle.owned(kind, pk), action, body)
        data = cycle.view(cycle.owned(kind, pk))
        response = dict(data=data, meta=dict(version='http-v1', request_id=request_id))
        validate(response, config['response'])
        if action != 'get':
            db.execute(receipt.insert().values(user_id=owner, operation=op, key_digest=key_hash,
                                               digest=digest, response=response))
            uow.commit()
        return response
