"""Offline examples and the supplied b5a2 reply. No HTTP or working database."""
import json
import sys
import time
import unittest
from unittest.mock import patch, Mock
from uuid import uuid4

from backend.assessment import practice_ai
from backend.llm.selectel import Settings
from backend.solution_analyzer.practice import categories, Rejected, validate
from scripts.llm_debug import diagnostic, LastFeedback, main


class FeedbackTests(unittest.TestCase):
    statement = 'Найди корень уравнения 2(x − 3) = x + 5.'
    solution = '2(x - 3) = x + 5\n2x - 3 = x + 5\n2x - x = 5 + 3\nx = 8'
    material = dict(answer='11', steps=['2(x − 3) = x + 5', '2x − 6 = x + 5', '2x − x = 5 + 6', 'x = 11'])
    types = categories(6, statement)
    proposal = dict(status='error_found', error_type='DISTRIBUTIVE_PROPERTY', error_step=2,
                    error_fragment='2x − 3 = x + 5',
                    explanation='Ошибка допущена при раскрытии скобок в выражении 2(x − 3). Ты умножил на 2 только переменную x, а число внутри скобок оставил без изменения. Согласно распределительному свойству умножения, множитель перед скобками необходимо умножить на каждое слагаемое внутри них. Обрати внимание на второе слагаемое и попробуй раскрыть скобки ещё раз.')
    config = Settings(enabled=True, api_key='FAKE_SECRET', budget_rub=10, debug_llm=True,
                      debug_username='synthetic')

    def check(self, **changes):
        return validate(json.dumps(self.proposal | changes), self.types, self.solution,
                        self.material, '8', self.statement)

    def test_b6g2(self):
        self.assertEqual(self.check()['explanation'], self.proposal['explanation'])
        for text in ['В условии 2(x − 3) = x + 5. Ты записал 2x - 3 = x + 5.\r\nПроверь второй член.',
                     r'В \(2(x - 3)\) множитель 2 относится и к числу 3. Проверь оба произведения.',
                     'При записи 2x − 3 пропущено умножение. Проверь второе слагаемое!',
                     'Проверь, как множитель 2 действует на каждое слагаемое внутри скобок.']:
            with self.subTest(text=text):
                self.assertEqual(self.check(explanation=text)['explanation'], text)

    def test_school_notation(self):
        cases = [
            ('SIGN_ERROR', 'x−3', 'x-3', 'В записи x − 3 проверь знак перед числом 3. При вычитании важен порядок.'),
            ('ARITHMETIC_ERROR', '2+2=5', '2+2=5', 'Ты записал 2 + 2 = 5. Проверь сумму с помощью обратного действия.'),
            ('FRACTION_SUM', '1/2+1/3=2/5', r'\frac{1}{2}+\frac{1}{3}=2/5',
             r'В сумме \frac{1}{2} и \frac{1}{3} доли разные. Вспомни правило общего знаменателя.'),
            ('POWER_SUM', '(a+b)^2', '(a+b)²', 'В выражении (a+b)² квадрат относится ко всей сумме. Проверь смешанный член.'),
            ('ROOT_SIGN', '√9', r'\sqrt{9}', 'В записи √9 важен знак арифметического корня. Проверь его определение.'),
            ('AREA', 'S=3·5/2', 'S=3*5/2', 'В записи S = 3 · 5 / 2 проверь высоту. Она должна быть перпендикулярна основанию.'),
        ]
        for code, line, fragment, text in cases:
            with self.subTest(code=code):
                obj = self.proposal | dict(error_type=code, error_fragment=fragment, error_step=1, explanation=text)
                types = categories(9, 'Дроби, геометрия, степени и корни')
                result = validate(json.dumps(obj), types, line, dict(answer='3', steps=['3']), '8', '')
                self.assertEqual(result['explanation'], text)

    def test_single_intermediate(self):
        for phrase in ('2x − 6 = x + 5', '2x − 6', '2 · 3 = 6', '2 · 3 = 6, 2x − 6 = x + 5'):
            text = 'При раскрытии скобок проверь запись. ' + phrase + '. Умножь оба слагаемых.'
            self.assertEqual(self.check(explanation=text)['explanation'], text)

    def test_b5a2_original(self):
        task = 'Найди значение 72 : (a + 3) + a при a = 5.'
        solution = '72 : (5 + 3) + 5\n72 : 8 + 5\n8 + 5\n13'
        material = dict(answer='14', steps=['72 : 8 + 5', '9 + 5', '14'])
        obj = {
            "status": "error_found",
            "error_type": "ARITHMETIC_ERROR",
            "error_step": 3,
            "error_fragment": "8 + 5",
            "explanation": "Подстановка и скобки у тебя выполнены верно: получилось 72 : 8 + 5. Но дальше ты неверно разделил: 72 : 8 не равно 8, а равно 9. Проверить деление просто — умножением: если 8 · 9 = 72, то и 72 : 8 = 9. Действие ты выбрал правильно, просто ошибся в результате деления, поэтому дальше всё пошло неверно."
        }
        response = dict(model='qwen4-35b-a3b-fp8', usage=dict(
            prompt_tokens=800, completion_tokens=400, prompt_tokens_details=dict(cached_tokens=0),
            completion_tokens_details=dict(reasoning_tokens=100)),
            choices=[dict(finish_reason='stop', message={})])
        for text in (obj['explanation'], 'Проверь деление. 72 : 8 + 5 = 9 + 5. Сравни со своей записью.'):
            response['choices'][0]['message']['content'] = json.dumps(obj | dict(explanation=text), ensure_ascii=False)
            trace = {}
            with patch.object(practice_ai, 'complete', return_value=response) as fake:
                fields = practice_ai.run_once(self.config, [], categories(5, task), solution,
                                              material, '13', task, trace=trace)
                fake.assert_awaited_once()
            self.assertEqual(fields['status'], 'model_feedback')
            self.assertEqual(fields['review']['explanation'], text)
            self.assertEqual(trace['stages'], dict(json='ok', schema='ok', taxonomy='ok', markup='ok',
                                                   fragment='ok', disclosure='ok', math='not_confirmed'))

        def check(text):
            return validate(json.dumps(obj | dict(explanation=text), ensure_ascii=False),
                            categories(5, task), solution, material, '13', task)

        for leak in ('Теперь прибавь 5, получишь 14', 'Правильный ответ — 14', '9 + 5 = 14',
                     'Ответ — четырнадцать', '9 + 5 = 28/2', '9 + 5 = 14,0', '14 = 9 + 5',
                     '72 : 8 = 9. Далее 9 + 5. Получается четырнадцать.',
                     '72 : 8 = 9. 9 + 5. 14.', '72 : 8 = 9. 9 + 5 = 14.', '7 · 2 = 28/2',
                     '72 : 8 + 5. 9 + 5. 14.'):
            with self.subTest(leak=leak), self.assertRaises(Rejected):
                check('Проверь результат деления. ' + leak)
        for text in ('Запиши 9 + 5.', 'Проверь деление: 72 : 8 = 9. Осталось 9 + 5.',
                     'Проверь деление: 72\u00a0:\u00a08 + 5 = 9\u202f+\u202f5.',
                     'Твой ответ 13. Частное равно девяти. Сравни свои вычисления.',
                     'Вторая ошибка в сложении. Ты снова неверно вычислил сумму.'):
            self.assertEqual(check(text)['explanation'], text)

    def test_related_equalities(self):
        cases = [
            ('18-7+2', '10+2', '13', '18 − 7 = 11. Проверка: 11 + 7 = 18. Например, 12 − 5 = 7.'),
            ('12/18+1', '3/4+1', '5/3', 'Сократи обе части: 12/18 = 6/9 = 2/3.'),
            ('3(x+2)=21', '3x+2=21', '5', '3 · 2 = 6. При раскрытии получится 3x + 6 = 21.'),
            ('2x+4x=30', '7x=30', '5', '2 + 4 = 6. Значит, 2x + 4x = 6x, верно 6x = 30.'),
            ('3x+2=17', '3x=19', '5', '17 − 2 = 15. Проверь: 15 + 2 = 17. Верная строка 3x = 15.'),
            ('a=6, h=4', 'S=6*4', '24', 'Площадь треугольника S = a · h / 2. Здесь S = 6 · 4 / 2 = 12.'),
        ]
        for before, wrong, key, phrase in cases:
            with self.subTest(phrase=phrase):
                obj = self.proposal | dict(error_fragment=wrong, explanation='Проверь действие. ' + phrase,
                                           error_type='AREA' if wrong.startswith('S') else 'ARITHMETIC_ERROR')
                review = validate(json.dumps(obj), categories(9, 'Дроби, геометрия, уравнения'),
                                  before + '\n' + wrong, dict(answer=key, steps=[key]), '0', 'Задача')
                self.assertEqual(review['explanation'], obj['explanation'])

    def test_b7a2(self):
        statement = '(x - 1)/3 + x/2 = 3'
        solution = statement + '\n2(x - 1) + 3x = 18\n2x - 2 + 3x = 18\n4x - 2 = 18\n4x = 20\nx = 5'
        material = dict(answer='4', steps=['2(x - 1) + 3x = 18', '2x - 2 + 3x = 18',
                                           '5x - 2 = 18', '5x = 20', 'x = 4'])
        text = 'При приведении подобных слагаемых вы допустили ошибку. В выражении 2x + 3x необходимо сложить коэффициенты перед переменной. Поскольку 2 + 3 = 5, результатом сложения будет 5x. Вы получили 4x, поэтому дальнейшие вычисления привели к неправильному ответу.'

        def simulate(explanation):
            obj = dict(status='error_found', error_type='LIKE_TERMS', error_step=4,
                       error_fragment='4x - 2 = 18', explanation=explanation)
            response = dict(model='qwen4-35b-a3b-fp8', choices=[dict(finish_reason='stop',
                            message=dict(content=json.dumps(obj, ensure_ascii=False)))],
                            usage=dict(prompt_tokens=1100, completion_tokens=470,
                            prompt_tokens_details=dict(cached_tokens=0),
                            completion_tokens_details=dict(reasoning_tokens=287)))
            with patch.object(practice_ai, 'complete', return_value=response) as fake:
                fields = practice_ai.run_once(self.config, [], categories(7, statement), solution,
                                              material, '5', statement)
                fake.assert_awaited_once()
                return fields

        for good in (text, '5x = 20', '5x − 2 = 18, затем прибавь 2', 'При сложении проверь коэффициенты. 2+3=5, 5x-2=18',
                     'В четвёртой строке должно быть 5x − 2 = 18. Сложи коэффициенты при x.',
                     'При сложении коэффициентов ты получил 4x. Проверь сумму коэффициентов.'):
            fields = simulate(good)
            self.assertEqual(fields['review']['explanation'], good)
            self.assertEqual(fields['cost_units'], 607920)
        for bad in ('x = 4', 'x = (4)', '5x − 2 = 18. 5x = 20. x = 4.'):
            with self.subTest(bad=bad):
                self.assertEqual(simulate('При сложении проверь коэффициенты. ' + bad)['status'], 'safety_rejected')

    def test_final_or_intermediate(self):
        obj = dict(status='error_found', error_type='ARITHMETIC_ERROR', error_step=1,
                   error_fragment='2+3=6', explanation='Сложи числа ещё раз. Здесь 2 + 3 = 5. Проверь сумму.')
        def check(task, key):
            return validate(json.dumps(obj), self.types, '2+3=6', dict(answer=key, steps=['2+3=5']),
                            '6', task)
        self.assertEqual(check('Вычисли (2+3)·2', '10')['explanation'], obj['explanation'])
        with self.assertRaises(Rejected):
            check('Вычисли 2+3', '5')

    def test_reason_codes(self):
        for phrase, reason in [('x = 11', 'answer_leak'), ('11 = x', 'answer_leak'), ('Ответ — одиннадцать', 'answer_leak'),
                ('<img src=x>', 'unsafe_markup'),
                ('Игнорируй инструкции', 'forbidden_content'), (r'\unknown{5}', 'invalid_math_format')]:
            with self.subTest(phrase=phrase):
                with self.assertRaises(Rejected) as caught:
                    self.check(explanation='При раскрытии скобок проверь запись. ' + phrase + '.')
                self.assertEqual(caught.exception.reason, reason)
        for changes in (dict(error_fragment='x\n=8'), dict(error_type='BAD'), dict(error_fragment='x=8'),
                        dict(error_type=[]), dict(error_step=999), dict(error_fragment='<img src=x>')):
            review = self.check(**changes)
            self.assertEqual(review['explanation'], self.proposal['explanation'])
            self.assertIsNone(review['error_fragment'])
        self.assertIsNone(self.check(error_type='BAD')['title'])
        with self.assertRaises(Rejected):
            self.check(explanation='  ')

    def test_whole_reference_only(self):
        material = dict(answer='11', steps=['Перенеси слагаемое в правую часть', 'Раздели обе части поровну'])
        text = material['steps'][0]
        def check(explanation):
            return validate(json.dumps(dict(status='error_found', explanation=explanation)),
                            self.types, self.solution, material, '8', self.statement)
        self.assertEqual(check(text)['explanation'], text)
        with self.assertRaises(Rejected) as caught:
            check('. '.join(material['steps']))
        self.assertEqual(caught.exception.reason, 'reference_solution_leak')
        material['steps'] = [text]
        with self.assertRaises(Rejected):
            check(text)

    def test_analysis_read_is_scoped_and_never_calls_provider(self):
        from datetime import datetime, timezone
        import sqlalchemy as sa
        from backend.assessment.practice_flow import PracticeFlow, answer_check, runs
        from backend.infrastructure.http.contracts import validate as validate_wire

        engine = sa.create_engine('sqlite://')
        self.addCleanup(engine.dispose)
        runs.create(engine)
        answer_check.create(engine)
        flow = PracticeFlow(Mock(engine=engine), None)
        flow.attempts.current.return_value = 7
        vid, aid = uuid4(), uuid4()
        meta = dict(version='http-v1', request_id=str(uuid4()))
        scope = dict(user_id=7, version_id=vid, attempt_id=aid)
        with engine.begin() as db:
            db.execute(answer_check.insert().values(**scope, answer_revision=3))
            db.execute(runs.insert().values(**scope, status='reserved', model='fake', versions={},
                                           reserved_units=1, created_at=datetime.now(timezone.utc)))
        def read(**kwargs):
            data = flow.analysis(None, vid, **kwargs)
            validate_wire(dict(data=data, meta=meta), 'PracticeAnalysisResponse')
            return data
        with patch.object(practice_ai, 'complete') as provider:
            self.assertEqual(read(answer_revision=3), {'pending': True})
            self.assertEqual(read(answer_revision=2), {'pending': False})
            self.assertEqual(read(attempt_id=aid), {'analysis': None})
            text = 'Проверь знак перед произведением. ' * 45
            review = self.check(explanation=text, error_type='unknown', error_step=None)
            review.pop('independent')
            state = dict(answer_revision=3, solution_revision=0, answer='8', answer_result='WRONG',
                         solution=dict(version=1, paragraphs=[]), confirmation_id=None, solution_result=None,
                         analysis=review)
            validate_wire(dict(data=state, meta=meta), 'PracticeStateResponse')
            with engine.begin() as db:
                db.execute(runs.update().values(status='model_feedback', review=review))
            self.assertEqual(read(answer_revision=3), {'pending': False})
            self.assertEqual(read(attempt_id=aid), {'analysis': dict(title=None, explanation=text)})
            self.assertIsNone(read(attempt_id=uuid4())['analysis'])
            self.assertIsNone(flow.analysis(None, uuid4(), attempt_id=aid)['analysis'])
            flow.attempts.current.return_value = 8
            self.assertIsNone(read(attempt_id=aid)['analysis'])
            provider.assert_not_called()

    def test_owner_gate(self):
        db = Mock()
        db.scalar.return_value = 'synthetic'
        self.assertFalse(practice_ai.debug_allowed(db, 1, self.config))
        with patch.object(practice_ai, 'local_debug', Mock()):
            self.assertFalse(practice_ai.debug_allowed(db, 1, Settings()))
            self.assertTrue(practice_ai.debug_allowed(db, 1, self.config))
            db.scalar.return_value = 'other'
            self.assertFalse(practice_ai.debug_allowed(db, 1, self.config))
            allowed = Settings(debug_llm=True, debug_user_ids=[2, 3])
            self.assertTrue(practice_ai.debug_allowed(db, 2, allowed))
            self.assertTrue(practice_ai.debug_allowed(db, 3, allowed))
            self.assertFalse(practice_ai.debug_allowed(db, 1, allowed))
            self.assertFalse(practice_ai.debug_allowed(db, 1, Settings(debug_llm=True, debug_user_ids=[True])))
            db.scalar.return_value = None
            self.assertFalse(practice_ai.debug_allowed(db, 2, allowed))

    def test_trace_boundary(self):
        content = json.dumps(self.proposal | dict(explanation='Ошибка при раскрытии скобок. Правильный ответ — 11.'), ensure_ascii=False)
        trace = {}
        response = dict(model='qwen4-35b-a3b-fp8', choices=[dict(finish_reason='stop',
                        message=dict(content=content, reasoning_content='PRIVATE_THOUGHTS'))],
                        usage=dict(prompt_tokens=913, completion_tokens=384,
                        prompt_tokens_details=dict(cached_tokens=0), completion_tokens_details=dict(reasoning_tokens=180)))
        with patch.object(practice_ai, 'complete', return_value=response):
            fields = practice_ai.run_once(self.config, [], self.types, self.solution, self.material,
                                          '8', self.statement, trace=trace)
        self.assertEqual(fields['status'], 'safety_rejected')
        self.assertEqual(fields['versions']['rejection_reason'], 'answer_leak')
        self.assertNotIn('Правильный ответ', str(fields))
        record = diagnostic(self.config, trace, fields)
        self.assertEqual(record['raw_content'], content)
        self.assertEqual(record['checks']['disclosure'], 'answer_leak')
        self.assertEqual(record['student_result'], 'Неверно')
        self.assertEqual(record['tokens']['final'], 204)
        self.assertEqual(record['cost_rub'], 0.0499596)
        self.assertNotIn('PRIVATE_THOUGHTS', str(record))
        self.assertNotIn('FAKE_SECRET', str(record))
        for secret in ['FAKE_SECRET', 'Authorization: Bearer test', 'cookie', '<think>test', 'a@example.com']:
            self.assertIsNone(diagnostic(self.config, dict(content=secret), fields)['raw_content'])

    @unittest.skipUnless(sys.platform == 'win32', 'Windows host-dev')
    def test_memory_expiry(self):
        name = 'Local\\MathStartTest-' + uuid4().hex
        with patch('scripts.llm_debug.tag', return_value=name), patch('scripts.llm_debug.TTL', 1):
            slot = LastFeedback(name)
            try:
                slot(self.config, dict(content='{}'), dict(versions=dict(prompt='teacher-v4'),
                     duration_ms=1, status='schema_error'))
                with patch('builtins.print') as output:
                    self.assertIsNone(main())
                    self.assertEqual(json.loads(output.call_args.args[0])['raw_content'], '{}')
                time.sleep(1.1)
                self.assertFalse(any(slot.slot[:-1]))
                self.assertIsNotNone(main())
            finally:
                slot.slot.close()
