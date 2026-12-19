"""Opt-in HTTP checks on a freshly migrated synthetic PostgreSQL database."""
from unittest.mock import patch

import sqlalchemy as sa
from alembic import command
from starlette.testclient import TestClient

from backend import release_migrate
from backend.infrastructure.http.app import create_app
from backend.infrastructure.http.signing import Signer
from backend.migrations.upgrade import configuration, require_disposable
from backend.models.baseline import User
from backend.models.protocol import TargetSession
from backend.tests.test_evidence_finalization import KEY, ORIGIN, PostgreSQLFinalizationTests as Fixture
from backend.users.security import Security, csrf_secret
from backend.users.service import IdentityService


def exercise_migration(engine, *, upgrade):
    """Run on an empty marked database. Upgrade must preserve an existing user."""
    with engine.begin() as db:
        require_disposable(db)
        assert db.dialect.name == 'postgresql' and not sa.inspect(db).get_table_names()
        if upgrade:
            command.upgrade(configuration(db), 'v01_0012')
    if upgrade:
        existing, _ = Fixture.new_user(engine)
    engine.dispose()
    plan = release_migrate.preview(engine, KEY, 'TARGET_0012' if upgrade else 'FRESH')
    result = release_migrate.apply(engine, KEY, plan, release_migrate.plan_digest(plan), maintenance=True)
    assert result['status'] == 'APPLIED' and result['head'] == 'v01_0013'
    if upgrade:
        with engine.connect() as db:
            assert db.scalar(sa.select(User.id).where(User.id == existing.user_id)) == existing.user_id
    exercise_notes(engine)


def exercise_notes(engine):
    with engine.begin() as db:
        require_disposable(db)
    owner, token = Fixture.new_user(engine)
    other, second = Fixture.new_user(engine)
    identity = IdentityService(Security(engine, KEY, ORIGIN))
    app = create_app(engine, Signer(KEY), identity_service=identity, public_origin=ORIGIN)
    topics = [dict(slug=s, title=s, url='/materials/' + s, grade_id=1, subject_id=2) for s in ('one', 'two')]
    catalogue = dict(topics=topics, grades=[dict(id=1, slug='5-klass')], subjects=[dict(id=2, title='Math')])
    root = '/api/v1/notes/'
    path = root + 'one/'
    with (patch('backend.infrastructure.http.app.active_catalogue', return_value=catalogue),
          TestClient(app, base_url=ORIGIN) as client):
        assert client.get(root).status_code == 401
        client.cookies.set('sessionid', token)
        client.headers['X-Notes-Owner'] = str(owner.user_id)
        assert client.put(path, json={}).status_code == 403
        csrf = csrf_secret()
        client.cookies.set('csrftoken', csrf)
        client.headers.update({'X-CSRFToken': csrf, 'Origin': ORIGIN})
        assert client.post(path, json={}).status_code == 405
        assert client.put(root + 'unknown/', json={}).status_code == 404
        assert client.put(path, json={'user_id': other.user_id}).status_code == 400
        assert client.get(path).json()['data'] is None
        first = client.put(path, json={}).json()['data']
        assert first['grade'] == 5 and first['subject'] == 'Math'
        for value in (None, 42, 'x' * 1001, '\0'):
            assert client.patch(path, json={'comment': value}).status_code == 400
        text = '<b>' + '😀' * 997
        saved = client.patch(path, json={'comment': text}).json()['data']
        assert saved == {**first, 'comment': text}
        assert client.put(path, json={}).json()['data'] == saved
        assert client.request('DELETE', path, json={'comment': ''}).status_code == 409
        assert client.put(root + 'two/', json={}).status_code == 200
        topics[0].update(url='/new', title='New')
        response = client.get(root)
        assert 'no-store' in response.headers['cache-control']
        latest, earlier = response.json()['data']
        assert latest['slug'] == 'two' and earlier == {**saved, 'url': '/new', 'title': 'New'}

        client.cookies.set('sessionid', second)
        assert client.get(root).status_code == 403
        assert client.patch(path, json={'comment': ''}).status_code == 403
        client.headers['X-Notes-Owner'] = str(other.user_id)
        assert client.get(root).json()['data'] == []
        assert client.patch(path, json={'comment': ''}).status_code == 404
        assert client.put(path, json={}).json()['data']['comment'] == ''
        client.cookies.set('sessionid', token)
        client.headers['X-Notes-Owner'] = str(owner.user_id)
        assert client.get(path).json()['data'] == earlier
        assert client.patch(path, json={'comment': ''}).json()['data']['comment'] == ''
        assert client.request('DELETE', path, json={'comment': ''}).json()['data'] is None
        assert client.get(path).json()['data'] is None

    with engine.begin() as db:
        db.execute(sa.delete(TargetSession).where(TargetSession.user_id == owner.user_id))
        db.execute(sa.delete(User).where(User.id == owner.user_id))
        remaining = db.execute(sa.text('SELECT user_id FROM users_topic_note WHERE user_id IN (:a,:b)'),
                               dict(a=owner.user_id, b=other.user_id))
        assert remaining.scalars().all() == [other.user_id]
