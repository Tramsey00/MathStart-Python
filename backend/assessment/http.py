"""Strict, authenticated Attempt transport; no framework coercion or auto redirects."""
from fastapi import Request
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from backend.infrastructure.http import transport as wire
from backend.infrastructure.http.contracts import document
from .attempts import AttemptService, identifier
from .finalization import FinalizationService
from .history import list_attempt_history
from .practice_flow import PracticeFlow


def install(app, identity_service, signer, public_release, *, catalogue, public_page=None):
    service = AttemptService(identity_service, signer, public_release=public_release, public_page=public_page)
    from backend.adaptive_practice.routes import install as install_adaptive
    install_adaptive(app, service, catalogue)
    finalization = FinalizationService(service)
    install_practice_flow(app, identity_service, PracticeFlow(service, finalization))
    history = document('specs/api/schemas/attempt-history-v1.addendum.json')['operation']
    operations = [history, *(row for row in document('specs/api/http-policy-v1.json')['operations']
                             if row['tag'] == 'Attempts')]
    paths = {}
    for operation in operations:
        paths.setdefault(operation['path'], {})[operation['method'].upper()] = operation

    def handler(methods):
        async def endpoint(request: Request):
            identity = await run_in_threadpool(identity_service.authenticated, request)
            if request.method not in ('GET', 'HEAD', 'OPTIONS', 'TRACE'):
                identity_service.security.require_csrf(request)
            config = methods.get(request.method)
            if config is None:
                raise wire.invalid()
            operation = config['operation_id']
            if operation == 'list_attempt_history':
                data, pagination = await run_in_threadpool(list_attempt_history, service, identity, request.query_params)
                return wire.success(request, data, pagination=pagination, schema=config['response'])
            if operation == 'list_attempts':
                data, pagination = await run_in_threadpool(service.list, identity, request.query_params)
                return wire.success(request, data, pagination=pagination, schema=config['response'])
            wire.singleton_query(request.query_params, set())
            raw_id = request.path_params.get('id')
            if operation == 'get_attempt':
                return wire.success(request, await run_in_threadpool(service.get, identity, raw_id), schema=config['response'])
            body = await wire.parse_request(request, config['request'])
            # Reconstruct the canonical route rather than accepting client context.
            route = config['path'].replace('{id}', str(identifier(raw_id))) if raw_id else config['path']
            response, status = await run_in_threadpool(service.mutate, identity, operation, route, body,
                request.headers.get('idempotency-key'), wire.request_id(request), raw_id)
            reply = wire.json_response(response, status)
            if operation == 'submit_attempt' and status == 202:
                reply.background = BackgroundTask(finalization.resume, identity, response['data'])
            return reply
        return endpoint

    for path, methods in paths.items():
        app.add_api_route(path, handler(methods), methods=['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'TRACE'],
                          include_in_schema=False)
        for method, config in methods.items():
            app.state.implemented_routes.append({'path': path, 'method': method, 'operation_id': config['operation_id']})


def install_practice_flow(app, identity_service, flow):
    operations = (
        ('GET', '', 'get_practice_work', None, None),
        ('PUT', '', 'save_practice_work', 'save', 'PracticeSaveRequest'),
        ('POST', 'answer/', 'check_practice_answer', 'answer', 'PracticeAnswerRequest'),
        ('POST', 'solution/', 'check_practice_solution', 'solution', 'PracticeReviewRequest'),
        ('GET', 'submitted/', 'get_submitted_practice', None, None),
        ('GET', 'submitted/analysis/', 'get_practice_analysis', 'analysis', None),
        ('GET', 'submitted/completion/', 'get_practice_pilot_completion', 'completion', None),
        ('POST', 'submitted/answer/', 'submit_practice_answer_snapshot', 'answer', 'PracticeAnswerSnapshotRequest'),
        ('POST', 'submitted/solution/', 'submit_practice_solution_snapshot', 'solution', 'PracticeReviewSnapshotRequest'),
        ('POST', 'submitted/reveal/', 'reveal_practice_solution', 'reveal', 'PracticeRevealRequest'),
        ('POST', 'submitted/assess/', 'assess_practice_pilot_answer', 'assess', 'PracticePilotCheckRequest'),
        ('POST', 'submitted/diagnose/', 'diagnose_practice_pilot_solution', 'diagnose', 'PracticeDiagnoseRequest'),
    )

    def handler(methods):
        async def endpoint(request: Request):
            identity = await run_in_threadpool(identity_service.authenticated, request)
            config = methods.get(request.method)
            if config is None:
                raise wire.invalid()
            operation, schema, submitted = config
            params = wire.singleton_query(request.query_params,
                {'attempt_id', 'answer_revision'} if operation == 'analysis' else set())
            version_id = identifier(request.path_params['version_id'])
            expected_owner = request.headers.get('X-Practice-Owner')
            if submitted and (expected_owner is not None or operation == 'completion'):
                if expected_owner != str(identity.user_id):
                    raise wire.authentication_required()
            if operation == 'analysis':
                if len(params) != 1:
                    raise wire.invalid()
                if 'attempt_id' in params:
                    params['attempt_id'] = identifier(params['attempt_id'])
                else:
                    revision = params['answer_revision']
                    if not (revision.isascii() and revision.isdigit() and len(revision) <= 10
                            and int(revision) <= 2147483646):
                        raise wire.invalid()
                    params['answer_revision'] = int(revision)
                data = await run_in_threadpool(flow.analysis, identity, version_id, **params)
                return wire.success(request, data, schema='PracticeAnalysisResponse')
            if operation == 'completion':
                data = await run_in_threadpool(flow.get, identity, version_id, completion=True)
                return wire.success(request, data, schema='PracticeCompletionResponse')
            if schema is None:
                data = await run_in_threadpool(flow.get, identity, version_id, submitted=submitted)
            else:
                identity_service.security.require_csrf(request)
                body = await wire.parse_request(request, schema)
                if 'X-Training-Step' in request.headers:
                    raise wire.invalid()
                guard = None
                if operation == 'assess' and 'X-Diagnostic-Step' in request.headers:
                    from functools import partial
                    from backend.adaptive_practice.storage import current_step
                    guard = partial(current_step, token=request.headers['X-Diagnostic-Step'])
                data = await run_in_threadpool(flow.mutate, identity, version_id, operation, body,
                                               wire.request_id(request), submitted=submitted, step_guard=guard)
            response_schema = 'PracticeSubmittedResponse' if submitted else 'PracticeStateResponse'
            return wire.success(request, data, schema=response_schema)
        return endpoint

    paths = {}
    for method, suffix, operation_id, operation, schema in operations:
        path = '/api/v1/practice/{version_id}/' + suffix
        paths.setdefault(path, {})[method] = (operation, schema, suffix.startswith('submitted/'))
        app.state.implemented_routes.append({'path': path, 'method': method, 'operation_id': operation_id})
    for path, methods in paths.items():
        app.add_api_route(path, handler(methods), methods=list(methods), include_in_schema=False)
