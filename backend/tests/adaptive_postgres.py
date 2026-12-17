"""Opt-in N016 integration on an empty marked, freshly migrated PostgreSQL database."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from backend.adaptive_practice.routes import transition
from backend.assessment.attempts import AttemptService
from backend.assessment.edition import install_grades, skill_plan, store_candidate, validate_edition
from backend.assessment.finalization import FinalizationService
from backend.assessment.practice_flow import PracticeFlow
from backend.infrastructure.http.contracts import validate
from backend.migrations.upgrade import require_disposable
from backend.models.baseline import metadata
from backend.tests.test_assessment_bank import seed
from backend.tests.test_evidence_finalization import KEY, ORIGIN, PostgreSQLFinalizationTests as Fixture
from backend.users.security import Security
from backend.users.service import IdentityService


def exercise_loop(engine, package):
    with engine.begin() as conn:
        require_disposable(conn)
    rows = json.loads(Path(package).read_text(encoding='utf8'))['exercises']
    validate_edition(rows, [])
    seed(engine)
    pages = {}
    catalogue = dict(grades=[], topics=[], sections=[], subjects=[])
    with engine.begin() as conn:
        skills = install_grades(conn, skill_plan(rows)[0])
        for r in rows:
            slug = r['topic']
            if slug in pages:
                continue
            n = len(pages) + 2000
            grade = int(r['catalogue']['grade'].split('-')[0])
            gid = 801 if grade == 6 else grade
            if not any(g['id'] == gid for g in catalogue['grades']):
                g = dict(id=gid, slug=f'{grade}-klass', title=str(grade))
                catalogue['grades'].append(g)
                if grade != 6:
                    conn.execute(metadata.tables['content_grade'].insert().values(**g))
            for key, extra in [('subject', dict(grade_id=gid)), ('section', dict(subject_id=n))]:
                item = dict(id=n, slug='fixture'+str(n), title=slug, **extra)
                conn.execute(metadata.tables['content_'+key].insert().values(**item))
                catalogue[key+'s'].append(dict(item, order=n))
            page = dict(id=n, slug='test-'+slug, title=slug, grade_id=gid, subject_id=n,
                        section_id=n, page_type='topic', is_published=True)
            conn.execute(metadata.tables['content_contentpage'].insert().values(**page))
            pages[slug] = dict(page, url=r['catalogue']['url'], order=n)
            catalogue['topics'].append(pages[slug])
        ids = {k: v['id'] for k, v in pages.items()}
        for r in rows:
            for action in ('import', 'publish'):
                store_candidate(conn, r, ids, skills, action)
    identity, _ = Fixture.new_user(engine)
    other, _ = Fixture.new_user(engine)
    service = AttemptService(IdentityService(Security(engine, KEY, ORIGIN)), None,
                             public_page=lambda uow, slug: pages[slug[5:]])
    flow = PracticeFlow(service, FinalizationService(service))

    def call(command, owner=identity.user_id):
        with Session(engine) as db, db.begin():
            data = transition(db, owner, catalogue, command)
            validate(dict(data=data, meta=dict(version='http-v1', request_id=str(uuid4()))), 'AdaptiveResponse')
            return data

    def solve(ex):
        answer = next(r['answer'] for r in rows if r['code'] == ex['code'])
        flow.mutate(identity, UUID(ex['exercise_version']['id']), 'assess',
                    dict(answer_revision=1, answer=answer), str(uuid4()), submitted=True)

    with ThreadPoolExecutor(2) as workers:
        a, b = workers.map(call, [dict(action='test', token=None)] * 2)
    assert a == b == call(None)
    assert call(None, other.user_id)['run'] is None
    for _ in range(10):
        solve(a['run']['exercise'])
        cmd = dict(action='next', token=a['token'])
        if not a['run']['name'] and len(a['run']['items']) == 1:
            # A second tab confirmed after the first tab submitted a correct answer.
            cmd.update(action='confirm_skip', vid=a['run']['exercise']['exercise_version']['id'])
        a = call(cmd)
        assert call(cmd) == a
    assert a['run']['end'] == 'LIMIT_REACHED'
    assert {i['grade'] for i in a['run']['items']} == set(range(5, 11))
    assert all(i['result'] == 'correct' for i in a['run']['items'])
    print('diagnostic OK')
    from backend.assessment.reads import assisted_rows, project
    from backend.assessment.models import exercise
    from backend.progress.models import event
    import sqlalchemy as sa
    from backend.adaptive_practice.storage import runs
    from backend.assessment import training_work
    from backend.progress.training import achievements
    identity = other
    owner = other.user_id
    target = [r for r in rows if r['primary']=='negative_numbers' and r['catalogue']['grade']=='6-klass']
    with Session(engine) as db:
        tasks = project(db, db.execute(assisted_rows().where(
            exercise.c.code.in_([r['code'] for r in target]))).all())
    assert tasks
    for ex in tasks:
        assert not call(None, owner)['offers']
        for rev in (1, 2):
            flow.mutate(identity, UUID(ex['exercise_version']['id']), 'assess',
                        dict(answer_revision=rev, answer='999999'), str(uuid4()), submitted=True)
        answer = next(r['answer'] for r in target if r['code']==ex['code'])
        flow.mutate(identity, UUID(ex['exercise_version']['id']), 'assess',
                    dict(answer_revision=3, answer=answer), str(uuid4()), submitted=True)
    offer = call(None, owner)['offers'][0]
    start = dict(action='train', vid=offer['vid'], token=None)
    with ThreadPoolExecutor(2) as workers:
        a, b = workers.map(lambda cmd: call(cmd, owner), [start, start])
    assert a == b
    for index in range(3):
        assert not a['run']['end']
        assert 'answer' not in a['run']['exercise']
        with Session(engine) as db, db.begin():
            row = db.execute(sa.select(runs).where(runs.c.owner==owner, runs.c.active)).one()
            item = row.snapshot['items'][-1]
            for rev in (1, 2):
                body = dict(answer_revision=rev, answer=item['answer'] if rev==2 and index<2 else '999999')
                training_work.assess(db, owner, KEY, item, body)
                training_work.assess(db, owner, KEY, item, body)
                assert len(item['submissions'])==rev
            db.execute(runs.update().where(runs.c.id==row.id).values(snapshot=row.snapshot))
        cmd = dict(action='next', token=a['token'])
        a = call(cmd, owner)
        assert call(cmd, owner) == a
    assert a['run']['end']=='SUCCESS' and a['run']['back']==target[0]['catalogue']['url']
    assert a['run']['score']==dict(numerator=2, denominator=3, passed=True)
    repeat = call(dict(action='repeat', token=a['token'], vid=offer['vid']), owner)
    assert repeat['run']['score'] is None
    call(dict(action='abandon', token=repeat['token']), owner)
    with Session(engine) as db:
        assert (6,'negative_numbers') in achievements(db, owner)
    identity, _ = Fixture.new_user(engine)
    owner = identity.user_id
    for ex in tasks:
        solve(ex)
    assert not call(None, owner)['offers']
    print('training OK')

    from types import SimpleNamespace
    from unittest.mock import patch
    from starlette.testclient import TestClient
    from backend.infrastructure.http.app import create_app
    from backend.infrastructure.http.signing import Signer
    from backend.models.baseline import StudentProfile
    from backend.adaptive_practice.storage import runs
    app = create_app(engine, Signer(KEY), identity_service=service.identity, public_origin=ORIGIN)
    path = '/api/v1/adaptive/'
    release = SimpleNamespace(index={'catalogue':catalogue})
    for grade in catalogue['grades']:
        user, cookie = Fixture.new_user(engine)
        with Session(engine) as db, db.begin():
            db.add(StudentProfile(user_id=user.user_id, selected_grade_id=grade['id']))
        with TestClient(app, base_url=ORIGIN) as client, patch(
                'backend.infrastructure.http.app.active_release', return_value=release):
            client.cookies.set('sessionid', cookie)
            csrf = client.get('/api/v1/auth/csrf/').json()['data']['csrf_token']
            headers = {'X-CSRFToken':csrf, 'Origin':ORIGIN, 'X-Practice-Owner':str(user.user_id)}
            assert client.get(path, headers={**headers, 'X-Practice-Owner':str(owner)}).status_code==401
            def post(action, token, **extra):
                reply = client.post(path, headers=headers, json=dict(action=action,token=token, **extra))
                assert reply.status_code==200, reply.status_code
                return reply.json()['data']
            current = post('test', None)
            assert client.get(path, headers=headers).json()['data']==current
            with Session(engine) as db:
                transition(db, user.user_id, catalogue, dict(action='finish',token=current['token'],
                    vid=current['run']['exercise']['exercise_version']['id']))
                db.rollback()
                assert db.scalar(sa.select(runs.c.active).where(runs.c.owner==user.user_id))
            assert current['run']['policy']=='general-v3'
            assert post('next', current['token'])==current
            assert client.post(path, headers=headers, json=dict(action='skip',token=current['token'])).status_code==400
            assert client.post(path, headers=headers, json=dict(
                action='confirm_skip',token=current['token'],vid=str(uuid4()))).status_code==400
            def confirm(snapshot):
                vid = snapshot['run']['exercise']['exercise_version']['id']
                return post('confirm_skip', snapshot['token'], vid=vid)
            for n in range(6):
                previous = current
                current = confirm(previous)
                assert confirm(previous)==current
                assert current['run']['error_count']==n+1
                assert current['run']['items'][n]['result']=='skip'
            assert {i['grade'] for i in current['run']['items'][:6]}==set(range(5,11))
            if grade['id']==5:
                for _ in range(4):
                    current = confirm(current)
                assert current['run']['error_count']==10
                assert current['run']['end']=='LIMIT_REACHED'
            else:
                current = post('finish', current['token'], vid=current['run']['exercise']['exercise_version']['id'])
                assert current['run']['end']=='FINISHED_EARLY'
                assert current['run']['unassigned']==3 and current['run']['error_count']==10
            assert current['run']['grade'] is None
            with Session(engine) as db:
                assert db.scalar(sa.select(StudentProfile.selected_grade_id).where(
                    StudentProfile.user_id==user.user_id))==grade['id']
                assert not db.scalar(sa.select(event.c.event_id).where(event.c.user_id==user.user_id))
    print('HTTP, profile, isolation, skip, abandon, rollback OK')

    from backend.assessment.attempt_models import exposure
    from backend.models.baseline import utc_now
    exhausted, _ = Fixture.new_user(engine)
    with Session(engine) as db, db.begin():
        db.execute(exposure.insert(), [
            dict(user_id=exhausted.user_id, version_id=r.version_id, max_help_level=3,
                 revealed_at=utc_now(), positive_credit_used=False) for r in db.execute(assisted_rows())])
    empty = call(dict(action='test',token=None),exhausted.user_id)
    assert empty['run']['items']==[] and empty['run']['end']=='NO_CANDIDATE'
    assert empty['run']['grade'] is None and not empty['offers']
    print('revealed versions OK')
