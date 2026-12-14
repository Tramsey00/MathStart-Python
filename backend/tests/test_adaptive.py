"""MS-N016 targeted policy and disposable PostgreSQL scenarios."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from backend.adaptive_practice.policy import Candidate, choose, focus, itinerary, practice_exit, streak_after
from backend.adaptive_practice.catalogue import return_route
from backend.adaptive_practice.models import item
from backend.assessment.bank import archive
from backend.assessment.models import exercise, version, exercise_skill, validation
from backend.assessment.package import digest
from backend.assessment.templates import TEMPLATES
from backend.assessment.checker_spec import template_validation_spec
from backend.knowledge.models import skill
from backend.migrations.upgrade import require_disposable
from backend.models.baseline import StudentProfile, utc_now
from backend.progress.models import event, state
from backend.progress.service import ProgressService
from backend.tests import test_evidence_finalization as fixtures
from backend.tests.test_assessment_bank import seed


class Policy(unittest.TestCase):
    def test_graph(self):
        graph = dict(t=['a','b','a'], a=['d','c'], b=['c'], c=['e'], d=[], e=[])
        self.assertEqual(itinerary(graph, graph), ['d','e','c','a','b','t'])
        self.assertEqual(focus(graph, {}, 't'), ('c','LOW_CONFIDENCE_DIAGNOSTIC'))
        scores = dict(a=(21,30), b=(50,30), c=(22,45), d=(22,40), e=(1,70))
        self.assertEqual(focus(graph, scores, 't')[0], 'a')
        scores['a'] = (22,30)
        self.assertEqual(focus(graph, scores, 't')[0], 'c')
        self.assertEqual(focus(graph, dict.fromkeys(graph,(50,30)), 't'), ('t','TARGET'))
        self.assertEqual(focus(graph, {}, 'unknown')[1], 'NO_CANDIDATE')
        self.assertEqual(itinerary(dict(t=['b'],b=['t'],a=[]), ['t','a']), ['a'])
        self.assertEqual(len(itinerary(dict.fromkeys(range(12), []), range(12))), 10)

    def test_ranking(self):
        a = Candidate('a','1','a',1,1,'FINAL_ANSWER',True,1)
        pool = [replace(a, difficulty=i, vid=str(i), exercise=str(i)) for i in range(1,5)]
        for score, expected in [((39,30),1),((40,30),2),((69,30),2),((70,30),3),((80,29),2)]:
            self.assertEqual(choose(pool[::-1],score,set(),set(),'TARGET')[0].difficulty, expected)
        self.assertEqual(choose([a],(0,0),set(),set(),'TARGET')[0], a)
        for other, win in [(replace(a, primary=False, importance=5),False),
                           (replace(a, importance=2),True), (replace(a, code='b'),False),
                           (replace(a, version=2),False), (replace(a, mode='STEP_BY_STEP'),False)]:
            for opts in ([other,a],[a,other]):
                self.assertEqual(choose(opts,(0,30),set(),set(),'TARGET')[0], other if win else a)
        self.assertEqual(choose([a,other],(0,30),set(),set(),'TARGET',deep=True)[0],other)
        self.assertEqual(choose(pool,(0,30),{'1'},{'2'},'TARGET')[1], 'REPEAT_POOL_EXHAUSTED')
        self.assertEqual(choose(pool,(0,30),{'1'},set(),'TARGET')[0].vid, '2')
        self.assertEqual(choose([], (0,0),set(),set(),'TARGET')[1], 'NO_CANDIDATE')
        self.assertEqual(streak_after(['a','b'],'a',True), ['b','a'])
        self.assertEqual(streak_after(['a','b'],'c',False), [])

    def test_stop(self):
        self.assertIsNone(practice_exit(0, [], (70,60)))
        self.assertIsNone(practice_exit(1, [], (70,59)))
        self.assertIsNone(practice_exit(1, [], (69,60)))
        self.assertEqual(practice_exit(1, [], (70,60)), 'SUCCESS')
        self.assertEqual(practice_exit(7, list('abc'), (0,0)), 'SUCCESS')
        self.assertEqual(practice_exit(7, list('ab'), (0,0)), 'LIMIT_REACHED')

    def test_return(self):
        origin = dict(id=1,slug='one',grade_id=1,subject_id=2,section_id=3,url='/materials/5-math-1')
        catalogue = dict(grades=[dict(id=1,slug='5-klass')], subjects=[dict(id=2,slug='math')],
                         sections=[dict(id=3,slug='numbers')], topics=[origin])
        self.assertEqual(return_route(catalogue,origin)['url'], origin['url'])
        catalogue['topics'] = [dict(origin,id=2)]
        self.assertIn('section=numbers', return_route(catalogue,origin)['url'])
        catalogue['topics'] = []
        self.assertEqual(return_route(catalogue,origin)['url'], '/materials')


def publish(engine, topic, code, number, *, generic=False):
    # Synthetic fixture uses the existing N013 test answer and published retry template.
    schema = 'integer-final-v1' if generic else 'practice-retry-answer-v1'
    template = TEMPLATES[schema]
    eid, vid = uuid4(), uuid4()
    with engine.begin() as db:
        db.execute(exercise.insert().values(id=eid, code=f'n016_{code}_{number}',
                                           topic_id=topic['id'], created_at=utc_now()))
        public = template.public_contract()
        if generic:
            public.update(allowed_help_actions=['HINT','REVEAL'],hint_policy={'allowed':True,'levels':[1]})
        else:
            public['practice_card'] = {'title': 'Проверка'}
        db.execute(version.insert().values(id=vid,exercise_id=eid,version=1,status='DRAFT',
            mode=template.mode,difficulty=2,statement='Проверка N016',public_schema=public,
            schema_code=schema,provenance='synthetic',digest='a'*64))
        private = dict(checker_type=template.checker,checker_version=1,answer_key='-2',accepted_variants=[],
                       validation_spec=template_validation_spec(template),canonical_solution=[fixtures.PRIVATE])
        db.execute(validation.insert().values(version_id=vid, **private, digest=digest(private)))
        db.execute(exercise_skill.insert().values(version_id=vid,role='PRIMARY',
            skill_id=db.scalar(sa.select(skill.c.id).where(skill.c.code == code))))
        if generic:
            reviewed = dict(version_id=str(vid),level=1,text='Синтетическая подсказка')
            db.execute(fixtures.hint.insert().values(**(reviewed | dict(version_id=vid)),reviewed_digest=digest(reviewed)))
        db.execute(version.update().where(version.c.id == vid).values(status='PUBLISHED'))
    return vid


def setup_bank(engine):
    topics = seed(engine)
    topic = next(iter(topics.values()))
    topic.update(grade_id=801,subject_id=802,section_id=810,url='/materials/6-math-9',title='Проверка')
    for i in range(3):
        publish(engine, topic, 'integer_number_line', i)
    publish(engine, topic, 'negative_numbers', 0)
    catalogue = dict(topics=[topic],grades=[dict(id=801,slug='6-klass')],
                     subjects=[dict(id=802,slug='matematika',title='Математика',grade_id=801)],sections=[dict(id=810,slug='numbers')])
    return SimpleNamespace(index=dict(catalogue=catalogue), page=lambda slug: topics[slug])


@unittest.skipUnless(os.getenv('MATHSTART_N016_TEST_URL'), 'Requires new marked N016 PostgreSQL')
class Sessions(unittest.TestCase):
    client = fixtures.PostgreSQLFinalizationTests.client
    events = fixtures.PostgreSQLFinalizationTests.events
    safe_read = fixtures.PostgreSQLFinalizationTests.safe_read

    @classmethod
    def setUpClass(cls):
        url = sa.engine.make_url(os.environ['MATHSTART_N016_TEST_URL'])
        if url.host != '127.0.0.1' or not url.database.startswith('test_ms7_mig_v01_n016'):
            raise RuntimeError('Expected isolated N016 database')
        cls.engine = sa.create_engine(url, hide_parameters=True)
        cls.addClassCleanup(cls.engine.dispose)
        with cls.engine.begin() as db:
            require_disposable(db)
            if db.scalar(sa.select(sa.func.count()).select_from(skill)):
                raise RuntimeError('Requires empty disposable schema')
            if not db.scalar(sa.text("SELECT 1 FROM pg_roles WHERE rolname='local_runtime'")):
                db.exec_driver_sql('CREATE ROLE local_runtime')
            fixtures.grant_runtime_privileges(db.connection.driver_connection)
        cls.release = setup_bank(cls.engine)
        cls.runtime = fixtures.PostgreSQLFinalizationTests.runtime_engine(cls.engine)
        cls.addClassCleanup(cls.runtime.dispose)

    def setUp(self):
        identity = fixtures.IdentityService(fixtures.Security(self.runtime, fixtures.KEY, fixtures.ORIGIN))
        self.app = fixtures.create_app(self.runtime, fixtures.Signer(fixtures.KEY), identity_service=identity)
        self.owner, self.token = fixtures.PostgreSQLFinalizationTests.new_user(self.runtime)
        with Session(self.engine) as db, db.begin():
            db.add(StudentProfile(user_id=self.owner.user_id,selected_grade_id=801,onboarding_complete=False))
        self.enterContext(patch('backend.infrastructure.http.app.active_release',return_value=self.release))
        self.enterContext(patch('backend.infrastructure.http.app.active_page',
                                side_effect=lambda *args: self.release.page(args[-1])))
        self.http, self.headers = self.enterContext(self.client())
        topic = self.release.index['catalogue']['topics'][0]
        self.start = dict(target_skill_code='integer_number_line',origin_topic=dict(id=topic['id'],slug=topic['slug']))
        self.base = '/api/v1/practice/sessions/'

    def post(self, path, body, key=None, *, revealed=False, **headers):
        r = self.http.post(path, json=body,headers=self.headers | {'Idempotency-Key':key or str(uuid4())} | headers)
        self.assertIn(r.status_code,(200,201),r.text)
        if revealed:
            self.assertTrue(r.json()['data']['state']['revealed'])
            self.assertIn(fixtures.PRIVATE,r.json()['data']['state']['answer_help']['revealed']['steps'])
        else:
            self.assertNotIn(fixtures.PRIVATE, r.text)
        return r.json()['data']

    def answer(self, data, text='-2', revision=1, *, revealed=False):
        current = data['current_item']
        vid = current['exercise']['exercise_version']['id']
        return self.post(f'/api/v1/practice/{vid}/submitted/assess/',dict(answer_revision=revision,answer=text),
                         revealed=revealed, **{'X-Session-Item':current['id']})

    def test_diagnostics(self):
        opts = self.safe_read(self.http,'/api/v1/learning-sessions/')
        self.assertEqual(opts['skill_codes'], ['integer_number_line','negative_numbers'])
        base = '/api/v1/diagnostics/sessions/'
        data = self.post(base,dict(skill_codes=opts['skill_codes'][::-1]))
        path = base + data['id'] + '/'
        self.assertEqual(data,self.safe_read(self.http,path))
        self.assertEqual(self.answer(data)['state']['answer_result'],'CORRECT')
        self.answer(data)
        self.assertEqual([e['event_kind'] for e in self.events()],['DIAGNOSTIC_CORRECT'])
        data = self.post(path+'next/',dict(action='ADVANCE',current_item_id=data['current_item']['id']))
        skip = dict(action='SKIP',current_item_id=data['current_item']['id'])
        done = self.post(path+'next/',skip,'skip')
        self.assertEqual(done,self.post(path+'next/',skip,'skip'))
        self.assertEqual(done['item_count'],2)
        self.assertEqual(done['results'][-1]['outcome'],'SKIP')
        self.assertEqual(len(self.events()),1)
        with Session(self.engine) as db:
            stored = db.scalar(sa.select(state.c.result).where(state.c.user_id == self.owner.user_id))
            self.assertEqual(stored, ProgressService().replay(db,self.owner.user_id,'integer_number_line'))

    def test_success(self):
        data = self.post(self.base,self.start)
        path = self.base + data['id'] + '/'
        for i in range(3):
            self.answer(data)
            data = self.post(path+'next/',dict(action='ADVANCE',current_item_id=data['current_item']['id']))
            self.assertEqual(data['independent_correct_streak'], i+1)
        self.assertEqual(data['exit_reason'],'SUCCESS')
        self.assertEqual(data['return_route']['reason'],'ORIGIN')
        self.assertEqual(len(self.events()),3)

    def test_concurrent_limit(self):
        with ThreadPoolExecutor(2) as pool:
            def create(key):
                return self.http.post(self.base,json=self.start,headers=self.headers | {'Idempotency-Key':key})
            replies = list(pool.map(create,['one','two']))
            self.assertEqual(sorted(r.status_code for r in replies),[201,409])
            data = next(r.json()['data'] for r in replies if r.status_code == 201)
            path = self.base + data['id'] + '/'
            with self.client(fixtures.PostgreSQLFinalizationTests.new_user(self.runtime)[1]) as (other,_):
                self.assertEqual(other.get(path).status_code,404)
            for i in range(7):
                skip = dict(action='SKIP',current_item_id=data['current_item']['id'])
                a,b = pool.map(lambda _: self.post(path+'next/',skip,str(i)),range(2))
                self.assertEqual(a,b)
                data = a
            self.assertEqual(data['exit_reason'],'LIMIT_REACHED')
            self.assertFalse(self.events())
            with self.engine.connect() as db:
                self.assertEqual(db.scalar(sa.select(sa.func.count()).select_from(item)
                    .where(item.c.user_id == self.owner.user_id)),7)

    def test_repeat_without_second_credit(self):
        data = self.post(self.base,self.start)
        path = self.base + data['id'] + '/'
        for i in range(3):
            current = data['current_item']
            if i == 0:
                self.answer(data)
            data = self.post(path+'next/',dict(action='SKIP' if i else 'ADVANCE',current_item_id=current['id']))
        self.assertEqual(data['selection_reason'],'REPEAT_POOL_EXHAUSTED')
        self.answer(data,revision=2)
        data = self.post(path+'next/',dict(action='ADVANCE',current_item_id=data['current_item']['id']))
        self.assertEqual(data['results'][-1]['outcome'],'REPEAT')
        self.assertEqual(data['independent_correct_streak'],0)
        self.assertEqual(len(self.events()),1)

    def test_no_candidate_and_start_zero(self):
        data = self.post('/api/v1/diagnostics/sessions/',dict(skill_codes=['linear_parentheses']))
        self.assertEqual(data['exit_reason'],'NO_CANDIDATE')
        self.assertTrue(data['start_zero_available'])
        profile = self.post('/api/v1/onboarding/complete/',dict(selected_grade_id=801,mode='START_ZERO'))
        self.assertTrue(profile['onboarding_complete'])
        self.assertFalse(self.events())

    def test_parallel_finish_next(self):
        data = self.post(self.base,self.start)
        path = self.base + data['id'] + '/'
        def send(action):
            body = (dict(reason='ABANDONED') if action == 'finish' else
                    dict(action='SKIP',current_item_id=data['current_item']['id']))
            return self.http.post(path+action+'/',json=body,headers=self.headers | {'Idempotency-Key':str(uuid4())})
        with ThreadPoolExecutor(2) as pool:
            finish, advance = pool.map(send,['finish','next'])
        self.assertEqual(finish.status_code,200)
        self.assertIn(advance.status_code,(200,409))
        end = self.safe_read(self.http,path)
        self.assertEqual(end['state'],'ABANDONED')
        self.assertEqual(end['item_count'],1 + (advance.status_code == 200))
        self.assertFalse(self.events())

    def test_recommendation(self):
        base = '/api/v1/diagnostics/sessions/'
        data = self.post(base,dict(skill_codes=['negative_numbers']))
        self.answer(data, '1')
        done = self.post(base+data['id']+'/next/',dict(action='ADVANCE',current_item_id=data['current_item']['id']))
        route = done['results'][0]['practice']
        start = dict(target_skill_code=route['skill'], origin_exercise_id=route['exercise'],
                     origin_topic=dict(id=route['topic'],slug=route['slug']))
        practice = self.post(self.base,start)
        self.assertEqual(practice['selection_reason'],'LOW_CONFIDENCE_DIAGNOSTIC')
        self.assertEqual(practice['current_item']['exercise']['skill_codes'], ['integer_number_line'])
        self.assertTrue(practice['return_route']['url'].endswith(route['exercise']))

    def test_reveal(self):
        base = '/api/v1/diagnostics/sessions/'
        body = dict(skill_codes=['negative_numbers'])
        data = self.post(base, body)
        self.answer(data, '1')
        self.answer(data, '2', 2, revealed=True)
        self.answer(data, '-2', 3, revealed=True)
        done = self.post(base+data['id']+'/next/',dict(action='ADVANCE',current_item_id=data['current_item']['id']))
        self.assertEqual(done['results'][0]['outcome'],'REVEALED')
        self.assertEqual([e['event_kind'] for e in self.events()],['DIAGNOSTIC_WRONG']*2)
        empty = self.post(base,body)
        self.assertEqual(empty['exit_reason'],'NO_CANDIDATE')
        self.assertTrue(empty['start_zero_available'])

    def test_rollback_and_stale(self):
        data = self.post(self.base,self.start)
        path = self.base + data['id'] + '/'
        action = dict(action='ADVANCE',current_item_id=data['current_item']['id'])
        def send():
            return self.http.post(path+'next/',json=action,headers=self.headers | {'Idempotency-Key':str(uuid4())})
        self.assertEqual(send().status_code,409)
        self.assertEqual(self.safe_read(self.http,path),data)
        self.answer(data,'1')
        self.answer(data,'-2',2)
        self.assertEqual(send().status_code,200)
        self.assertEqual(send().status_code,409)
        resumed = self.safe_read(self.http,path)
        self.assertEqual(resumed['independent_correct_streak'],1)
        self.assertEqual(resumed['item_count'],2)
        self.assertEqual(len(self.events()),2)

    def temporary_exercise(self, code, number, *, generic=False):
        topic = self.release.index['catalogue']['topics'][0]
        publish(self.engine,topic,code,number,generic=generic)
        self.addCleanup(archive,self.engine,f'n016_{code}_{number}',1)

    def test_help_and_unsupported(self):
        codes = ['sign_rules_add_sub','sign_rules_mul_div']
        for k in codes:
            self.temporary_exercise(k,0,generic=True)
        base = '/api/v1/diagnostics/sessions/'
        data = self.post(base,dict(skill_codes=codes))
        for index, value in enumerate(('-2','sin(1)')):
            current = data['current_item']
            path = '/api/v1/attempts/'+current['attempt_id']+'/'
            if not index:
                self.post(path+'hints/',dict(contract_version=1,level=1))
            saved = self.http.put(path+'draft/',headers=self.headers,json=dict(contract_version=1,
                expected_revision=1,draft=dict(payload=dict(answer=value),steps=[])))
            self.assertEqual(saved.status_code,200)
            submitted = self.http.post(path+'submit/',headers=self.headers | {'Idempotency-Key':str(uuid4())},
                                       json=dict(contract_version=1,expected_revision=2))
            self.assertEqual(submitted.status_code,202)
            data = self.post(base+data['id']+'/next/',dict(action='ADVANCE',current_item_id=current['id']))
        self.assertEqual([r['outcome'] for r in data['results']],['HELP','UNSUPPORTED'])
        self.assertEqual(self.events(),[])

    def test_archive(self):
        self.temporary_exercise('linear_parentheses',9)
        base = '/api/v1/diagnostics/sessions/'
        data = self.post(base,dict(skill_codes=['linear_parentheses']))
        path = base + data['id'] + '/'
        current = data['current_item']
        archive(self.engine,current['exercise']['code'],1)
        self.assertIsNone(self.safe_read(self.http,path)['current_item']['exercise'])
        advanced = self.post(path+'next/',dict(action='ADVANCE',current_item_id=current['id']))
        self.assertEqual(advanced['results'][0]['outcome'],'ARCHIVED')
        self.assertFalse(self.events())

    def test_ten(self):
        with self.engine.connect() as db:
            codes = sorted(db.scalars(sa.select(skill.c.code)))
        self.assertEqual(len(codes),10)
        for k in codes:
            self.temporary_exercise(k,20)
        base = '/api/v1/diagnostics/sessions/'
        data = self.post(base,dict(skill_codes=codes))
        for index in range(10):
            current = data['current_item']
            self.assertEqual(current['exercise']['skill_codes'],[data['skill_itinerary'][index]])
            data = self.post(base+data['id']+'/next/',dict(action='SKIP',current_item_id=current['id']))
        self.assertEqual(data['item_count'],10)
        self.assertEqual(data['exit_reason'],'LIMIT_REACHED')
        self.assertIsNone(data['current_item'])
        self.assertFalse(self.events())

    def test_abandon(self):
        data = self.post(self.base,self.start)
        path = self.base + data['id'] + '/'
        finish = dict(reason='ABANDONED')
        result = self.post(path+'finish/',finish)
        self.assertEqual(result,self.post(path+'finish/',finish))
        self.assertEqual(result['state'],'ABANDONED')
        self.assertFalse(self.events())
