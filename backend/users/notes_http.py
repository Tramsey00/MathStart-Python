"""Account-bound notes API. The expected owner header only detects account switches."""
from fastapi import Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

from backend.infrastructure.http import transport as wire
from backend.infrastructure.uow import UnitOfWork
from backend.models.baseline import User
from .notes import operate
from .service import validate_current


async def parse_comment(request):
    if request.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
        raise wire.invalid()
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 16384:
            raise wire.APIError(400, 'LIMIT_EXCEEDED', 'Body too large.')
        raw.extend(chunk)
    try:
        body = wire.decode_json(raw)
        fields = set() if request.method == 'PUT' else {'comment'}
        if not isinstance(body, dict) or set(body) != fields:
            raise wire.invalid()
        comment = body.get('comment', '')
        if not isinstance(comment, str) or len(comment) > 1000 or '\0' in comment:
            raise wire.invalid()
        comment.encode('utf-8')
        return comment
    except (ValueError, RecursionError, OverflowError):
        raise wire.invalid() from None


def install(app, identity, catalogue):
    security = identity.security

    def execute(auth, slug, method, comment):
        with UnitOfWork(identity.engine) as uow:
            published = catalogue(uow)
            # Match Identity lock order before the note FK checks its owner.
            lock = None if method == 'GET' else {'key_share': True}
            user = uow.session.get(User, auth.user_id, with_for_update=lock)
            if user is None or not user.is_active:
                raise wire.authentication_required()
            validate_current(uow.session, auth, user, security.keys, lock=method != 'GET')
            result = operate(uow.session, user.id, published, slug, method, comment)
            if method != 'GET':
                uow.commit()
            return result

    async def endpoint(request: Request):
        slug = request.path_params.get('slug')
        allowed = ['GET'] if slug is None else ['GET', 'PUT', 'PATCH', 'DELETE']
        if request.method not in allowed:
            return Response(status_code=405, headers={'Allow': ', '.join(allowed), 'Cache-Control': 'private, no-store'})
        wire.singleton_query(request.query_params, set())
        auth = await run_in_threadpool(security.authenticate, request)
        if auth is None:
            raise wire.authentication_required()
        if request.headers.getlist('x-notes-owner') != [str(auth.user_id)]:
            raise wire.forbidden()
        comment = None
        if request.method != 'GET':
            security.require_csrf(request)
            comment = await parse_comment(request)
        return wire.success(request, await run_in_threadpool(execute, auth, slug, request.method, comment))

    app.add_api_route('/api/v1/notes/', endpoint, methods=['GET'], include_in_schema=False)
    app.add_api_route('/api/v1/notes/{slug}/', endpoint, methods=['GET', 'PUT', 'PATCH', 'DELETE'],
                      include_in_schema=False)
