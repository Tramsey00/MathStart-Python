"""Training sessions share locking, persistence and the submitted-practice wire format."""
from datetime import datetime, timezone

import sqlalchemy as sa
from fastapi import Request
from starlette.concurrency import run_in_threadpool

from backend.assessment import training_work
from backend.assessment.attempts import conflict
from backend.assessment.training_bank import EDITION, variant
from backend.infrastructure.http import transport as wire
from backend.infrastructure.uow import UnitOfWork
from backend.progress.training import achievements, completion_event
from backend.progress.bank_mastery import displayed, score
from .rules import eligible
from .storage import lock_owner, runs


PLAN_SIZE = 3


def summary(run):
    event = run.get('progress_event')
    if not event:
        return None
    return {key: event[key] for key in ('numerator', 'denominator', 'passed')}


def options(bank, history):
    latest = {}
    rounds = {}
    for row in history:
        run = row.snapshot
        if run['policy'] != EDITION:
            continue
        key = run['origin']['grade'], run['target']
        rounds[key] = rounds.get(key, 0) + 1
        if summary(run):
            latest.setdefault(key, summary(run))
    for key, group in sorted(bank.groups.items()):
        previous = latest.get(key)
        mastered = all(t['independent'] for t in group)
        if not eligible(group, mastered) and not (previous and all(t['done'] for t in group)):
            continue
        topics = {t['topic']: bank.topics[t['topic']] for t in group}
        theory = [dict(title=t['title'], url=t['url']) for t in topics.values()]
        for t in group:
            if t['vid'] in bank.rows:
                yield t, dict(vid=t['vid'], exercise=str(bank.rows[t['vid']].id), name=t['name'],
                              grade=t['grade'], skill=t['skill'], theory=theory, score=previous, resume=False), rounds.get(key, 0)


def start(bank, history, command, *, restarting=False):
    selected = next((entry for entry in options(bank, history) if entry[0]['vid']==command.get('vid')), None)
    if not selected:
        raise wire.invalid()
    choice, offer, number = selected
    if restarting:
        active = history[0].snapshot
        if choice['skill'] != active['target'] or choice['grade'] != active['origin']['grade']:
            raise wire.invalid()
    elif bool(offer['score']) != (command['action']=='repeat'):
        raise wire.invalid()
    origin = bank.origin(choice)
    topic = bank.topics[choice['topic']]
    plan = [dict(variant(choice['skill'], choice['grade'], slot, number, topic),
                 grade=choice['grade'], skill=choice['skill'], topic=topic['id'], title=topic['title'])
            for slot in range(PLAN_SIZE)]
    return dict(policy=EDITION, target=choice['skill'], name=choice['name'], origin=origin,
                planned=len(plan), items=[plan[0]], remaining=plan[1:], end=None)


def advance(run, owner, run_id, action):
    if action == 'abandon':
        run['end'] = 'ABANDONED'
        return
    if action != 'next':
        raise wire.invalid()
    current = run['items'][-1]
    result = training_work.outcome(current)
    if not result:
        return
    current['result'] = {'independent':'correct', 'hinted':'help'}.get(result, result)
    if run['remaining']:
        run['items'].append(run['remaining'].pop(0))
        return
    event = completion_event(run, owner, run_id, datetime.now(timezone.utc))
    run['progress_event'] = event
    run['end'] = 'SUCCESS' if event['passed'] else 'LIMIT_REACHED'


def install(app, service):
    def execute(identity, token, vid, body):
        with UnitOfWork(service.engine) as uow:
            db = uow.session
            lock_owner(db, identity.user_id)
            owner = service.current(db, identity)
            row = db.execute(sa.select(runs).where(runs.c.owner==owner, runs.c.active)).one_or_none()
            if not row or row.snapshot['policy'] != EDITION or row.snapshot['token'] != token:
                raise conflict()
            run = row.snapshot
            item = next((i for i in run['items'] if i['vid'] == vid), None)
            if item is None or (body is not None and item is not run['items'][-1]):
                raise conflict()
            if body is not None:
                training_work.assess(db, owner, service.identity.security.key, item, body)
                db.execute(runs.update().where(runs.c.id==row.id, runs.c.owner==owner).values(snapshot=run))
            response = training_work.submitted(item)
            uow.commit()
            return response

    async def endpoint(request: Request):
        identity = await run_in_threadpool(service.identity.authenticated, request)
        if request.headers.get('X-Practice-Owner') != str(identity.user_id):
            raise wire.authentication_required()
        wire.singleton_query(request.query_params, set())
        body = None
        if request.method == 'POST':
            service.identity.security.require_csrf(request)
            body = await wire.parse_request(request, 'PracticePilotCheckRequest')
        data = await run_in_threadpool(execute, identity, request.headers.get('X-Training-Step'),
                                       request.path_params['vid'], body)
        return wire.success(request, data, schema='PracticeSubmittedResponse')

    base = '/api/v1/adaptive/{vid}/submitted/'
    for method, suffix in [('GET', ''), ('POST', 'assess/')]:
        app.add_api_route(base+suffix, endpoint, methods=[method], include_in_schema=False)
        app.state.implemented_routes.append(dict(path=base+suffix, method=method, operation_id=method.lower()+'_training_work'))


def dashboard(db, owner, bank, history, offers, current):
    # One row per grade and skill, even when practice spans several topics.
    awards = achievements(db, owner)
    subjects = {s['id']: s['title'] for s in bank.catalogue['subjects']}
    choices = {}
    mastery = {}
    for offer in offers:
        key = offer['grade'], offer['skill']
        if key in choices:
            continue
        group = bank.groups[key]
        value = score([bank.credits[t['vid']] for t in group], False)
        mastery[key] = 100 if key in awards else float(displayed(value.ratio))
        names = dict.fromkeys(subjects[bank.topics[t['topic']]['subject_id']] for t in group)
        choices[key] = dict(offer, mastery=mastery[key], recommended=mastery[key] < 100, subject=', '.join(names),
                            count=current['planned'] if offer['resume'] else PLAN_SIZE)
    ordered_choices = sorted(choices.values(), key=lambda o: not o['resume'])
    completed = []
    for row in history:
        run = row.snapshot
        if not run['target'] or run['end'] not in ('SUCCESS', 'LIMIT_REACHED', 'NO_CANDIDATE'):
            continue
        grade = run['origin']['grade']
        key = grade, run['target']
        event = run.get('progress_event')
        details = []
        for item in run['items']:
            checks = item.get('submissions', [])
            last = checks[-1] if checks else None
            details.append(dict(statement=item.get('exercise', {}).get('statement', item['title']),
                                answer=last['request']['answer'] if last else None,
                                correct=last['correct'] if last else item['result']=='correct',
                                result=item['result']))
        completed.append(dict(id=str(row.id), grade=grade, skill=run['target'], name=run['name'],
                              at=event['at'] if event else None, score=summary(run),
                              mastered=key in awards or mastery.get(key)==100 or
                                       (key in bank.groups and all(t['independent'] for t in bank.groups[key])),
                              correct=sum(d['correct'] for d in details), details=details))
    return ordered_choices, completed
