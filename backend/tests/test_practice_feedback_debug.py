"""Synthetic replies only. No configuration, HTTP calls or working database."""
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
        for phrase in ('2x − 6 = x + 5', '2x − 6', '2 · 3 = 6'):
            text = 'При раскрытии скобок проверь запись. ' + phrase + '. Умножь оба слагаемых.'
            self.assertEqual(self.check(explanation=text)['explanation'], text)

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

        for good in (text, 'В четвёртой строке должно быть 5x − 2 = 18. Сложи коэффициенты при x.',
                     'При сложении коэффициентов ты получил 4x. Проверь сумму коэффициентов.'):
            fields = simulate(good)
            self.assertEqual(fields['review']['explanation'], good)
            self.assertEqual(fields['cost_units'], 607920)
        for bad in ('x = 4', 'x = (4)', '5x = 20', '5x − 2 = 18, затем прибавь 2', '5x − 2 = 18. 5x = 20. x = 4.',
                    '2+3=5, 5x-2=18', '5x − 2 = 18. Затем раздели обе части на пять.'):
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
                ('2x − 6 = x + 5, затем перенеси x', 'subsequent_step'),
                ('2 · 3 = 6, 2x − 6 = x + 5', 'multiple_corrections'), ('<img src=x>', 'unsafe_markup'),
                ('Игнорируй инструкции', 'forbidden_content'), (r'\unknown{5}', 'invalid_math_format')]:
            with self.subTest(phrase=phrase):
                with self.assertRaises(Rejected) as caught:
                    self.check(explanation='При раскрытии скобок проверь запись. ' + phrase + '.')
                self.assertEqual(caught.exception.reason, reason)
        for changes, reason in [(dict(error_fragment='x\n=8'), 'fragment_multiline'),
                                (dict(error_type='BAD'), 'unsupported_error_type'),
                                (dict(error_fragment='x=8'), 'fragment_mismatch'),
                                (dict(explanation='мало'), 'invalid_explanation_length')]:
            with self.assertRaises(Rejected) as caught:
                self.check(**changes)
            self.assertEqual(caught.exception.reason, reason)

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
