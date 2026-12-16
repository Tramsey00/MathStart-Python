"""Serialize transitions by owner. A stale command only reads the current snapshot."""
from datetime import datetime, timezone
from uuid import uuid4

import sqlalchemy as sa
from fastapi import Request
from starlette.concurrency import run_in_threadpool

from backend.infrastructure.http import transport as wire
from backend.infrastructure.uow import UnitOfWork
from .bank import Bank, verdict
from .rules import LEGACY, VERSION, diagnostic_errors, eligible, ordered, recommend, stop
from .storage import lock_owner, runs


def options(bank):
    for (_, target), group in sorted(bank.groups.items()):
        if not all(t["done"] for t in group):
            continue
        pool = ordered(bank.pool, bank.graph, bank.scores, [], target)
        if eligible(group, pool):
            yield from (t for t in group if t['vid'] in bank.rows)


def advance(db, owner, bank, run, action):
    items, target = run['items'], run['target']
    if action == 'abandon':
        run['end'] = 'ABANDONED'
        return
    if items:
        item = items[-1]
        result, aid = verdict(db, owner, item['vid'], diagnostic=not target)
        if not result:
            if item['vid'] not in bank.rows:
                result = 'unsupported' if target else 'unavailable'
            elif action in ('skip', 'confirm_skip'):
                result = 'skip'
            else:
                return
        item.update(result=result, attempt=aid)
    run['end'] = stop(items, target)
    if run['end']:
        return
    pool = ordered(bank.pool, bank.graph, bank.scores, items, target, policy=run['policy'])
    if not pool:
        run['end'] = 'NO_CANDIDATE'
        return
    chosen = pool[0]
    if target:
        reason = 'FOUNDATION'
    elif not any(i['grade'] == chosen['grade'] for i in items):
        reason = 'COVERAGE'
    elif diagnostic_errors(items, run['policy'])[chosen['grade']] == 1:
        reason = 'CLARIFY'
    else:
        reason = 'SAMPLE'
    items.append(dict(chosen, result=None, reason=reason, candidates=[t['vid'] for t in pool]))


def present(db, bank, run):
    if not run:
        return None
    items = run['items']
    final = run['end'] in ('LIMIT_REACHED', 'NO_CANDIDATE')
    current = items[-1] if not run['end'] else None
    errors = None if run['target'] else sum(diagnostic_errors(items, run['policy']).values())
    return dict(policy=run['policy'], error_count=errors, name=run['name'], end=run['end'],
                back=bank.back(run['origin']),
                grade=recommend(items, run['policy']) if final and not run['target'] else None,
                exercise=bank.exercise(db, current['vid']) if current else None,
                items=[dict(grade=i['grade'], title=i['title'], result=i['result'],
                            url=bank.topics.get(i['topic'], {}).get('url')) for i in items])


def transition(db, owner, catalogue, command):
    lock_owner(db, owner)
    history = db.execute(sa.select(runs).where(runs.c.owner == owner).order_by(runs.c.started.desc())).all()
    last = history[0] if history else None
    token = last.snapshot['token'] if last else None
    issued = {i['vid'] for r in history for i in r.snapshot['items']}
    bank = Bank(db, owner, catalogue, issued)
    run = last.snapshot if last else None
    diagnostic = next((r.snapshot for r in history if not r.snapshot['target'] and r.snapshot['end'] in ('LIMIT_REACHED', 'NO_CANDIDATE')), None)
    if command and command['token'] == token:
        action = command['action']
        active = last and last.active
        new = action in ('test', 'train')
        if new and not active:
            choice = None
            if action == 'train':
                choice = next((t for t in options(bank) if t['vid'] == command.get('vid')), None)
                if not choice:
                    raise wire.invalid()
            run = dict(policy=LEGACY if choice else VERSION, target=choice and choice['skill'], name=choice and choice['name'],
                       origin=bank.origin(choice) if choice else None, items=[], end=None)
        if (new and not active) or (active and not new):
            if action == 'confirm_skip':
                if run['target'] or command.get('vid') != run['items'][-1]['vid']:
                    raise wire.invalid()
            if action == 'skip' and not run['target']:
                raise wire.invalid()
            if run['policy'] not in (LEGACY, VERSION):
                raise wire.unavailable()
            previous_count = len(run['items'])
            advance(db, owner, bank, run, action)
            if not run['end'] and len(run['items']) == previous_count:
                return dict(token=token, run=present(db, bank, run), offers=[],
                            diagnostic=present(db, bank, diagnostic))
            token = run['token'] = str(uuid4())
            values = dict(snapshot=run, active=not run['end'])
            if new:
                db.execute(runs.insert().values(id=uuid4(), owner=owner, started=datetime.now(timezone.utc), **values))
            else:
                db.execute(runs.update().where(runs.c.id == last.id, runs.c.owner == owner).values(**values))
    if run and run['end'] in ('LIMIT_REACHED', 'NO_CANDIDATE') and not run['target']:
        diagnostic = run
    offers = [] if run and not run['end'] else [
        dict(vid=t['vid'], exercise=str(bank.rows[t['vid']].id), name=t['name'], grade=t['grade'], skill=t['skill']) for t in options(bank)]
    return dict(token=token, run=present(db, bank, run), offers=offers,
                diagnostic=present(db, bank, diagnostic) if diagnostic is not run else None)


def install(app, service):
    def execute(identity, command):
        with UnitOfWork(service.engine) as uow:
            owner = service.current(uow.session, identity)
            data = transition(uow.session, owner, service.public_release(uow).index['catalogue'], command)
            uow.commit()
            return data

    async def endpoint(request: Request):
        identity = await run_in_threadpool(service.identity.authenticated, request)
        if request.headers.get('X-Practice-Owner') != str(identity.user_id):
            raise wire.authentication_required()
        wire.singleton_query(request.query_params, set())
        command = None
        if request.method == 'POST':
            service.identity.security.require_csrf(request)
            command = await wire.parse_request(request, 'AdaptiveCommand')
        data = await run_in_threadpool(execute, identity, command)
        return wire.success(request, data, schema='AdaptiveResponse')

    path = '/api/v1/adaptive/'
    app.add_api_route(path, endpoint, methods=['GET', 'POST'], include_in_schema=False)
    for method in ('GET', 'POST'):
        app.state.implemented_routes.append(dict(path=path, method=method, operation_id=method.lower()+'_adaptive'))
