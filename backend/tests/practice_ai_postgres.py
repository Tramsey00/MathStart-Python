"""Opt-in synthetic practice only, on a fresh marked PostgreSQL database."""
from concurrent.futures import ThreadPoolExecutor
import json
from unittest.mock import patch
from uuid import uuid4

import sqlalchemy as sa

from backend.assessment.ai_run import runs
from backend.assessment.attempt_models import analysis_record
from backend.assessment.attempts import AttemptService
from backend.assessment.bank import store_candidate
from backend.assessment.finalization import FinalizationService
from backend.assessment.models import exercise, skill, version
from backend.assessment.practice_flow import PracticeFlow
from backend.infrastructure.http.contracts import validate
from backend.infrastructure.http.transport import APIError
from backend.llm.selectel import Settings
from backend.migrations.upgrade import require_disposable
from backend.tests.test_assessment_bank import seed
from backend.tests.test_evidence_finalization import KEY, ORIGIN, PostgreSQLFinalizationTests as Fixture
from backend.users.security import Security
from backend.users.service import IdentityService


def exercise_loop(engine):
    with engine.begin() as db:
        require_disposable(db)
    topics = seed(engine)
    owner, _ = Fixture.new_user(engine)
    service = AttemptService(IdentityService(Security(engine, KEY, ORIGIN)), None,
                             public_page=lambda uow, slug: topics[slug])
    flow = PracticeFlow(service, FinalizationService(service))

    def task(kind='solution'):
        row = dict(code='n017_' + uuid4().hex, version=1, topic=next(iter(topics)),
                   schema=f'practice-retry-{kind}-v1', difficulty=2, statement='Вычисли 2+2',
                   provenance='synthetic', primary='equation_balance', secondary=[],
                   answer='4', variants=[], solution=['Два плюс два', '4'])
        with engine.begin() as db:
            ids = dict(db.execute(sa.select(skill.c.code, skill.c.id)).all())
            for action in ('import', 'publish'):
                store_candidate(db, row, {k: v['id'] for k, v in topics.items()}, ids, action)
            return db.scalar(sa.select(version.c.id).where(version.c.exercise_id == exercise.c.id,
                                                          exercise.c.code == row['code']))

    calls = []
    explanation = 'В сумме 2 + 2 ты получил лишнюю единицу. Сравни обе части. Проверь сложение вычитанием.'

    async def fake(settings, chat):
        calls.append(chat)
        if len(calls) == 5:
            return dict(model='qwen4-35b-a3b-fp8', usage=dict(prompt_tokens=1214, completion_tokens=1024,
                        prompt_tokens_details=dict(cached_tokens=0),
                        completion_tokens_details=dict(reasoning_tokens=1024)),
                        choices=[dict(finish_reason='length', message=dict(content=''))])
        if len(calls) == 2:
            raise TimeoutError
        if len(calls) == 3:
            return dict(usage=dict(prompt_tokens=20, completion_tokens=40),
                        choices=[dict(finish_reason='stop', message=dict(content='{'))])
        candidate = dict(status='error_found', error_type='ARITHMETIC_ERROR', error_step=1,
                         error_fragment='2+2=5', explanation=explanation)
        if len(calls) == 4:
            candidate.update(error_type='COPY', error_fragment='2+3',
                             explanation='Вместо второго слагаемого 2 ты написал 3. Из-за этого изменилась сумма. Сверь исходные числа.')
        return dict(usage=dict(prompt_tokens=20, completion_tokens=40),
                    choices=[dict(finish_reason='stop', message=dict(content=json.dumps(candidate)))])

    def send(n, solution=None, answer='5', guard=None):
        body = dict(answer_revision=n, answer=answer)
        if solution:
            body['solution'] = dict(version=1, paragraphs=[dict(runs=[dict(type='text', text=solution)])])
        validate(body, 'PracticePilotCheckRequest')
        data = flow.mutate(owner, vid, 'assess', body, str(uuid4()), submitted=True, step_guard=guard)
        validate(dict(data=data, meta=dict(version='http-v1', request_id=str(uuid4()))), 'PracticeSubmittedResponse')
        return data['state']

    def refused(n):
        try:
            send(n, '2+2=5')
        except APIError as error:
            assert error.status == 409
        else:
            raise AssertionError('unexpected solution admission')

    settings = Settings(enabled=True, api_key='fake', budget_rub=10)
    with patch.object(Settings, 'load', return_value=settings), patch('backend.assessment.practice_ai.complete', fake):
        vid = task()
        refused(1)
        assert send(1)['answer_result'] == 'WRONG'
        assert send(2)['can_reveal']
        with patch.object(Settings, 'load', return_value=Settings()):
            assert not send(3, '2+2=5')['revealed']
        assert not calls
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: send(4, '2+2=5'), range(2)))
        assert len(calls) == 1
        state = flow.get(owner, vid, submitted=True)['state']
        assert state['analysis']['error_type'] == 'ARITHMETIC_ERROR' and 'answer_help' not in state
        assert state['analysis']['explanation'] == explanation
        with engine.connect() as db:
            prior = db.execute(sa.select(runs).where(runs.c.version_id == vid)).one()
        assert 'analysis' not in send(5, '2+2=6', '6')
        assert send(6, '2+2=4', '4')['answer_result'] == 'CORRECT'
        assert flow.get(owner, vid, completion=True)['completed_after_reveal'] is False
        assert len(calls) == 1
        with engine.connect() as db:
            awarded = db.scalars(sa.select(analysis_record.c.positive_credit_awarded).where(
                analysis_record.c.version_id == vid)).all()
            assert len(awarded) == 6 and sum(awarded) == 1
        vid = task()
        send(1)
        assert 'analysis' not in send(2, '2+2=5')
        send(3, '2+2=6')
        assert len(calls) == 2
        assert flow.mutate(owner, vid, 'reveal', dict(answer_revision=3), str(uuid4()), submitted=True)['state']['revealed']
        assert send(4, answer='4')['completed_after_reveal']
        vid = task('answer')
        send(1)
        refused(2)
        send(2)
        vid = task()
        send(1)
        send(2, '2+2=5', guard=lambda *_: True)
        vid = task()
        send(1)
        send(2, '2+2=4', '4')
        assert len(calls) == 2
        vid = task()
        send(1)
        with patch.object(Settings, 'load', return_value=Settings(enabled=True, api_key='fake',
                                                                  budget_rub=1, input_limit=60000)):
            assert 'analysis' not in send(2, '2+2=5')
            assert len(calls) == 2
        assert 'analysis' not in send(3, '2+2=5')
        assert 'analysis' not in send(4, '2+2=5')
        vid = task()
        send(1)
        send(2, '2+2=5')
        assert len(calls) == 3
        with patch.object(Settings, 'load', return_value=Settings(enabled=True, api_key='fake',
                                                                  budget_rub=10, requests_per_minute=5)):
            feedback = send(3, '2+3')['analysis']
            assert feedback['error_type'] == 'COPY'
            assert flow.get(owner, vid, submitted=True)['state']['analysis'] == feedback
            assert 'analysis' not in send(4, '2+4', '6')
            assert send(5, answer='4')['answer_result'] == 'CORRECT'
            assert len(calls) == 4
            vid = task()
            send(1)
            assert 'analysis' not in send(2, '2+2=5')
            assert 'analysis' not in send(3, '2+2=6')
            assert len(calls) == 5
        with engine.connect() as db:
            assert db.execute(sa.select(runs).where(runs.c.attempt_id == prior.attempt_id)).one() == prior
            row = db.execute(sa.select(runs).where(runs.c.version_id == vid)).one()
            assert row.versions['finish_reason'] == 'length' and row.versions['final_tokens'] == 0
            assert row.cost_units == 1083240 and row.reasoning_tokens == 1024
            assert sorted(db.scalars(sa.select(runs.c.status))) == [
                'confirmed', 'generation_limit', 'invalid_json', 'model_feedback', 'timeout']
