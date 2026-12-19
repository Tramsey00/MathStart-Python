"""Serialize transitions by owner. A stale command only reads the current snapshot."""
from datetime import datetime, timezone
from uuid import uuid4

import sqlalchemy as sa
from fastapi import Request
from starlette.concurrency import run_in_threadpool

from backend.assessment.history import diagnostic_history
from backend.infrastructure.http import transport as wire
from backend.infrastructure.uow import UnitOfWork
from .bank import Bank, verdict
from . import training
from .rules import LEGACY, PREVIOUS, VERSION, diagnostic_errors, ordered, recommend, stop
from .storage import lock_owner, runs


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
            elif action in ('skip', 'confirm_skip', 'finish'):
                result = 'skip'
            else:
                return
        item.update(result=result, attempt=aid)
    if action == 'finish':
        # The current item is assigned. Count only the feasible unassigned tail,
        # without inventing topics, skill evidence or Assessment attempts.
        available = min(len(bank.pool), max(0, run.get('planned', 10) - len(items)))
        run['unassigned'] = available
        run['end'] = 'FINISHED_EARLY'
        return
    run['end'] = stop(items, target)
    if not target and not run['end'] and len(items) >= run.get('planned', 10):
        run['end'] = 'NO_CANDIDATE'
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


def present(db, owner, bank, run):
    if not run:
        return None
    items = run['items']
    final = run['end'] in ('LIMIT_REACHED', 'NO_CANDIDATE', 'FINISHED_EARLY')
    history, statements = diagnostic_history(db, owner, items) if final and not run['target'] else ({}, {})
    current = items[-1] if not run['end'] else None
    unassigned = run.get('unassigned', 0)
    errors = None if run['target'] else sum(diagnostic_errors(items, run['policy']).values()) + unassigned
    exercise = None
    if current:
        exercise = current['exercise'] if run['policy'] == training.EDITION else bank.exercise(db, current['vid'])
    # Only issued variants are public. Future slots need a count, never a DTO.
    training_view = {}
    if run['policy'] == training.EDITION:
        training_view = dict(planned=run['planned'],
                             previous=[i['exercise'] for i in items[:-1]] if current else [],
                             answered_correctly=[bool(i['submissions'] and i['submissions'][-1]['correct'])
                                                 for i in items])
        training_view['correct_count'] = sum(training_view['answered_correctly'])
    return dict(**training_view, policy=run['policy'], error_count=errors, name=run['name'], end=run['end'],
                back=bank.back(run['origin']),
                grade=recommend(items, run['policy']) if final and not run['target'] else None,
                exercise=exercise, unassigned=unassigned, score=training.summary(run),
                items=[dict(grade=i['grade'], title=i['title'], result=i['result'],
                            history=history.get(i.get('attempt')), statement=statements.get(i['vid']),
                            url=bank.topics.get(i['topic'], {}).get('url')) for i in items])


def transition(db, owner, catalogue, command, *, dashboard=False):
    lock_owner(db, owner)
    history = db.execute(sa.select(runs).where(runs.c.owner == owner).order_by(runs.c.started.desc())).all()
    last = history[0] if history else None
    token = last.snapshot['token'] if last else None
    issued = {i['vid'] for r in history if r.snapshot['policy'] != training.EDITION for i in r.snapshot['items']}
    bank = Bank(db, owner, catalogue, issued)
    run = last.snapshot if last else None
    diagnostic = next((r.snapshot for r in history if not r.snapshot['target'] and r.snapshot['end'] in ('LIMIT_REACHED', 'NO_CANDIDATE', 'FINISHED_EARLY')), None)
    if command and command['token'] == token:
        action = command['action']
        active = last and last.active
        new = action in ('test', 'train', 'repeat')
        if active and action == 'repeat' and run['policy'] == training.EDITION:
            replacement = training.start(bank, history, command, restarting=True)
            db.execute(runs.update().where(runs.c.id == last.id, runs.c.owner == owner)
                       .values(active=False, snapshot=dict(run, end='ABANDONED')))
            run = replacement
            active = False
        elif new and not active:
            if action == 'test':
                run = dict(policy=VERSION, target=None, name=None, origin=None, items=[], end=None,
                           planned=min(10, len(bank.pool)))
                advance(db, owner, bank, run, action)
            else:
                run = training.start(bank, history, command)
        elif active and not new:
            previous_count = len(run['items'])
            if run['policy'] == training.EDITION:
                training.advance(run, owner, last.id, action)
            else:
                if run['policy'] not in (LEGACY, PREVIOUS, VERSION):
                    raise wire.unavailable()
                if action in ('confirm_skip', 'finish'):
                    if run['target'] or command.get('vid') != run['items'][-1]['vid']:
                        raise wire.invalid()
                if not run['target'] and action in ('skip', 'abandon'):
                    raise wire.invalid()
                advance(db, owner, bank, run, action)
            if not run['end'] and len(run['items']) == previous_count:
                # A read-only next keeps both the token and the available actions.
                active = False
        if (new and not active) or (active and not new):
            token = run['token'] = str(uuid4())
            values = dict(snapshot=run, active=not run['end'])
            if new:
                db.execute(runs.insert().values(id=uuid4(), owner=owner, started=datetime.now(timezone.utc), **values))
            else:
                db.execute(runs.update().where(runs.c.id == last.id, runs.c.owner == owner).values(**values))
    if run and run['end'] in ('LIMIT_REACHED', 'NO_CANDIDATE', 'FINISHED_EARLY') and not run['target']:
        diagnostic = run
    refreshed = db.execute(sa.select(runs).where(runs.c.owner == owner)
                           .order_by(runs.c.started.desc())).all() if command and run and run['end'] else history
    offers = []
    for _, offer, _ in training.options(bank, refreshed):
        if run and not run['end']:
            offer['resume'] = (run['policy'] == training.EDITION and offer['skill'] == run['target']
                               and offer['grade'] == run['origin']['grade'])
        offers.append(offer)
    extra = {}
    if dashboard:
        offers, extra['completed'] = training.dashboard(db, owner, bank, refreshed, offers, run)
    return dict(**extra, token=token, run=present(db, owner, bank, run), offers=offers,
                diagnostic=present(db, owner, bank, diagnostic) if diagnostic is not run else None)


def install(app, service, catalogue):
    training.install(app, service)

    def execute(identity, command, dashboard):
        with UnitOfWork(service.engine) as uow:
            # Never wait for publication files with the session row locked.
            topics = catalogue(uow)
            lock_owner(uow.session, identity.user_id)
            owner = service.current(uow.session, identity)
            data = transition(uow.session, owner, topics, command, dashboard=dashboard)
            uow.commit()
            return data

    async def endpoint(request: Request):
        identity = await run_in_threadpool(service.identity.authenticated, request)
        if request.headers.get('X-Practice-Owner') != str(identity.user_id):
            raise wire.authentication_required()
        view = wire.singleton_query(request.query_params, {'view'}).get('view')
        if view not in (None, 'training'):
            raise wire.invalid()
        command = None
        if request.method == 'POST':
            service.identity.security.require_csrf(request)
            command = await wire.parse_request(request, 'AdaptiveCommand')
        data = await run_in_threadpool(execute, identity, command, view == 'training')
        return wire.success(request, data, schema='AdaptiveResponse')

    path = '/api/v1/adaptive/'
    app.add_api_route(path, endpoint, methods=['GET', 'POST'], include_in_schema=False)
    for method in ('GET', 'POST'):
        app.state.implemented_routes.append(dict(path=path, method=method, operation_id=method.lower()+'_adaptive'))
