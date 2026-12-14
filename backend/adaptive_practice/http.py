from fastapi import Request
from starlette.concurrency import run_in_threadpool

from backend.assessment.attempts import AttemptService
from backend.infrastructure.http import transport as wire
from backend.infrastructure.http.contracts import document
from .service import run


def install(app, identity_service, release):
    attempts = AttemptService(identity_service, None, public_release=release)

    def handler(config):
        async def endpoint(request: Request):
            identity = await run_in_threadpool(identity_service.authenticated, request)
            wire.singleton_query(request.query_params, set())
            owner = request.headers.get('X-Practice-Owner')
            if owner is not None and owner != str(identity.user_id):
                raise wire.authentication_required()
            if request.method != config['method'].upper():
                raise wire.invalid()
            body = None
            if request.method == 'POST':
                identity_service.security.require_csrf(request)
                body = await wire.parse_request(request, config['request'])
            result = await run_in_threadpool(run, attempts, identity, config, request.path_params.get('id'),
                                             body, request.headers.get('Idempotency-Key'), wire.request_id(request))
            if config['operation_id'] == 'options_sessions':
                return wire.success(request, result, schema='SessionOptionsResponse')
            return wire.json_response(result, config['status'])
        return endpoint

    operations = [dict(method='get', path='/api/v1/learning-sessions/', operation_id='options_sessions')]
    operations.extend(op for op in document('specs/api/http-policy-v1.json')['operations']
                      if op['tag'] in ('Diagnostics', 'Practice'))
    for op in operations:
        method = op['method'].upper()
        app.add_api_route(op['path'], handler(op), methods=[method], include_in_schema=False)
        app.state.implemented_routes.append(dict(method=method, path=op['path'], operation_id=op['operation_id']))
