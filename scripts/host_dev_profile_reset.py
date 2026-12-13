"""Host-dev only: switch to a clean student using the Identity session store."""
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import Request
from starlette.concurrency import run_in_threadpool

from backend.infrastructure.http import transport as wire
from backend.infrastructure.locks import OrderedLocks
from backend.infrastructure.uow import UnitOfWork
from backend.models.baseline import IdentityReceipt, StudentProfile, User
from backend.models.protocol import TargetSession
from backend.users.security import revoke_lineage
from backend.users.service import conflict, profile_for, receipt, receipt_digest, receipt_key, user_data, validate_current

ORIGIN = 'http://127.0.0.1:8131'
PATH = '/api/_host-dev/profile-reset/'
OPERATION = 'host_dev_profile_reset'


def switch_profile(service, identity, key):
    security = service.security
    digest_key = receipt_key(key)
    scope = 'host-dev-reset:' + digest_key
    with UnitOfWork(service.engine) as uow:
        session = uow.session
        security.writer(session)
        locks = OrderedLocks(session)
        locks.namespace('identity', scope)
        saved = session.scalar(sa.select(IdentityReceipt).where(
            IdentityReceipt.scope == scope, IdentityReceipt.operation == OPERATION,
            IdentityReceipt.key_digest == digest_key))
        link = saved.response if saved else None
        source_lineage = UUID(link['source_lineage']) if link else identity.lineage_id
        target_lineage = UUID(link['target_lineage']) if link else uuid4()
        from_target = bool(saved and identity.user_id == saved.user_id and identity.lineage_id == target_lineage)
        if link and not from_target and str(identity.session_id) != link['source_session']:
            raise conflict('IDEMPOTENCY_CONFLICT')
        for lineage in sorted({source_lineage, target_lineage}):
            locks.namespace('identity', 'lineage:' + str(lineage))
        owner_ids = {identity.user_id, link['source_user'], saved.user_id} if link else {identity.user_id}
        owners = {user.id: user for user in session.scalars(
            sa.select(User).where(User.id.in_(owner_ids)).order_by(User.id).with_for_update())}
        owner = owners.get(identity.user_id)
        if owner is None or not owner.is_active:
            raise wire.authentication_required()
        validate_current(session, identity, owner, security.keys, lock=False)
        now = session.scalar(sa.select(sa.func.clock_timestamp()))
        if saved and saved.expires_at <= now:
            raise conflict()
        if from_target:
            if not link['confirmed']:
                revoke_lineage(session, source_lineage, now)
                saved.response = {**link, 'confirmed': True}
                uow.commit()
            return user_data(session, owner), None

        if link:
            target = owners.get(saved.user_id)
            # A retry cannot reopen a target whose session was logged out or revoked.
            live_target = sa.select(TargetSession.id).where(
                TargetSession.user_id == saved.user_id, TargetSession.lineage_id == target_lineage,
                TargetSession.revoked_at.is_(None), TargetSession.expires_at > now).exists()
            if link['confirmed'] or target is None or not target.is_active or not session.scalar(sa.select(live_target)):
                raise conflict()
        else:
            grade = session.scalar(sa.select(StudentProfile.selected_grade_id).where(StudentProfile.user_id == owner.id))
            target = User(username='dev-' + uuid4().hex[:26], password='!' + uuid4().hex,
                          is_active=True, is_staff=False, is_superuser=False)
            session.add(target)
            session.flush()
            profile_for(session, target).selected_grade_id = grade
            saved = receipt(session, scope, OPERATION, digest_key,
                            receipt_digest(str(owner.id), OPERATION, PATH, {}), now)
            saved.user_id, saved.status = target.id, 200
            saved.response = {'source_session': str(identity.session_id), 'source_lineage': str(source_lineage),
                              'source_user': owner.id, 'target_lineage': str(target_lineage), 'confirmed': False}

        # Keep the source session usable until the destination proves it received the cookie.
        _, token, csrf = security.issue(session, target, now, lineage_id=target_lineage)
        result = user_data(session, target)
        uow.commit()
        return result, (token, csrf)


def install(app, service):
    security = service.security
    if security.origin != ORIGIN or security.secure or security.trusted_proxies or security.cutover_digest:
        raise ValueError('Profile reset requires the local host-dev Identity configuration')

    async def reset(request: Request):
        if not request.client or request.client.host != '127.0.0.1' or request.headers.get('origin') != ORIGIN:
            raise wire.forbidden()
        security.require_csrf(request)
        identity = await run_in_threadpool(service.authenticated, request)
        wire.singleton_query(request.query_params, set())
        await wire.parse_request(request, 'EmptyRequest')
        key = request.headers.get('idempotency-key', '')
        try:
            if len(key) != 36 or str(UUID(key, version=4)) != key:
                raise ValueError()
        except ValueError:
            raise wire.invalid() from None
        data, cookies = await run_in_threadpool(switch_profile, service, identity, key)
        response = wire.success(request, data, schema='UserResponse')
        return security.cookies(response, *cookies) if cookies else response

    app.add_api_route(PATH, reset, methods=['POST'], include_in_schema=False)
    # Register ahead of the public URL catch-all.
    app.router.routes.insert(0, app.router.routes.pop())
