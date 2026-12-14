"""Production scoring and Assessment decisions, no real learner writes."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace as Row
import unittest
from unittest.mock import patch
from uuid import uuid4

from backend.assessment.finalization import record_decision
from backend.assessment.practice import finish_retry_wrong
from backend.solution_analyzer.model import Verdict
from backend.progress.bank_mastery import average, displayed, primary_slots, project_bank, score


def task(vid, code='equation_balance', subject='algebra', **flags):
    return dict(dict(version_id=vid, topic=dict(subject_id=subject, title=vid), url=vid,
                     skills={code:'PRIMARY'}, done=True, wrong=False, revealed=False, help='none'), **flags)


def projection(tasks, evidence, reported=False):
    slots = primary_slots(tasks, evidence)
    records = [Row(id=k, code=k, name=k, reported=reported, finished=False, assessed=False) for k in slots]
    return project_bank(slots, records, {t['topic']['subject_id']: t['topic']['subject_id'] for t in tasks})


def decision(verdict, level=0, revealed=False, used=False):
    work = Row(skills=[Row(role='PRIMARY', code='equation_balance')], difficulty=2)
    row = Row(id=uuid4(), operation_id=uuid4(), user_id=1)
    exposure = Row(max_help_level=level, revealed_at=True if revealed else None, positive_credit_used=used)
    analysis = Row(verdict=verdict, safe_feedback='', prefix_status=None,
                   first_error_step_id=None, misconception_code=None)
    return record_decision(work, row, exposure, analysis, datetime.now(timezone.utc))


class BankMasteryTests(unittest.TestCase):
    def test_examples_and_report_replacement(self):
        for n in range(5):
            outcomes = ['independent'] * n + ['open'] * (4 - n)
            for report, expected in [(False, n * 25), (True, 60 + n * 10)]:
                result = score(outcomes, report)
                self.assertEqual(displayed(result.ratio), expected)
                self.assertEqual(result.status == 'MASTERED', n == 4)
                self.assertEqual(result.assessed, n > 0)
        self.assertEqual(score(['open'], False).status, 'NOT_STARTED')
        for n, expected in [(1,'91.67'), (2,'83.33'), (4,'66.67')]:
            for report in (True, False):
                result = score(['hinted'] * n + ['independent'] * (4-n), report)
                self.assertEqual(displayed(result.ratio), Decimal(expected))
                self.assertEqual(result.status, 'LEARNING')
        for result in ('wrong','revealed','unverified'):
            self.assertEqual(score([result], True).ratio, 0)
            self.assertEqual(score(['independent'] * 3 + [result], False).ratio, Fraction(3,4))

    def test_second_attempt_without_help(self):
        _, _, awarded, event = decision(Verdict.WRONG)
        self.assertFalse(awarded)
        self.assertEqual(event['event_kind'], 'WRONG_ATTEMPT')
        exposure = Row(revealed_at=None, max_help_level=0)
        with patch('backend.assessment.practice.pilot_wrong_count', return_value=0):
            self.assertEqual(finish_retry_wrong(None, Row(user_id=1), Row(id=uuid4()), exposure, None), {})
        self.assertEqual(exposure.max_help_level, 0)
        _, eligibility, awarded, event = decision(Verdict.CORRECT)
        self.assertTrue(awarded and eligibility['independent'])
        self.assertEqual(event['event_kind'], 'CORRECT_FIRST_TRY')
        for size in (1,2,3,4,5,10,101):
            evidence = {(str(i),'equation_balance'):'independent' for i in range(size)}
            for errors in (set(), set(range(size)), set(range(0,size,2))):
                tasks = [task(str(i),wrong=i in errors) for i in range(size)]
                for reported in (True,False):
                    projected = projection(tasks, evidence, reported)
                    self.assertEqual(projected['average_mastery'], 100)
                    self.assertEqual(projected['mastered_skill_count'], 1)
                    self.assertEqual(projected['skills'][0]['mastery'], 100)

    def test_assistance_is_sticky_and_never_earns_repeated_credit(self):
        for level in (1,2,3):
            _, eligibility, awarded, event = decision(Verdict.CORRECT, level)
            self.assertTrue(awarded)
            self.assertFalse(eligibility['independent'])
            self.assertEqual(event['event_kind'], 'CORRECT_AFTER_HINT')
            for revealed, used in ((False,True),(True,False),(True,True)):
                _, eligibility, awarded, event = decision(Verdict.CORRECT,level,revealed,used)
                self.assertFalse(awarded or eligibility['independent'])
                self.assertIsNone(event)
        a = projection([task('old',revealed=True)], {})
        self.assertEqual(a['average_mastery'], 0)
        self.assertTrue(a['skills'][0]['links'][0]['done'])
        self.assertEqual(projection([task('old')], {})['skills'][0]['links'][0]['result'], 'unverified')

    def test_version_replacement_archives_scope_and_expansion(self):
        history = {('v1','radical_simplify'):'hinted', ('v2','radical_simplify'):'independent'}
        old = task('v1','radical_simplify')
        new = task('v2','radical_simplify')
        extra = task('other','radical_simplify',done=False)
        self.assertEqual(projection([old],history)['average_mastery'], Decimal('66.7'))
        self.assertEqual(projection([new],{('v1','radical_simplify'):'independent'})['average_mastery'],0)
        self.assertEqual(projection([new],history)['average_mastery'],100)
        self.assertEqual(projection([new,extra],history)['average_mastery'],50)
        self.assertEqual(projection([extra],history)['average_mastery'],0)
        self.assertEqual(projection([new],history)['average_mastery'],100)
        self.assertIsNone(projection([],history)['average_mastery'])
        self.assertIsNone(score([],True))

    def test_replay_deduplication_secondary_and_order(self):
        tasks = [task('a',skills={'x':'PRIMARY','y':'SECONDARY'}), task('b','x',done=False), task('c','z')]
        evidence = {('a','x'):'independent',('a','y'):'independent',('c','z'):'independent'}
        for order in permutations(tasks):
            data = projection(list(order)*10, evidence)
            self.assertEqual(data['average_mastery'],75)
            self.assertEqual(data['active_skill_count'],2)
            self.assertEqual(data['mastered_skill_count'],1)
            self.assertEqual(data['subjects'][0]['average_mastery'],75)

    def test_rounding_and_prior_extremes(self):
        self.assertEqual(displayed(Fraction(1,32)), Decimal('3.13'))
        self.assertEqual(average([Fraction(1),Fraction(99999,100000)]),Decimal('99.9'))
        self.assertEqual(displayed(Fraction(999999,1000000)),Decimal('99.99'))
        # Binary self-report in production. Stress hypothetical priors without adding an input.
        for prior in (Fraction(0),Fraction(1,2),Fraction(3,5)):
            with patch('backend.progress.bank_mastery.SELF_REPORT',prior):
                for n in range(4):
                    self.assertLess(score(['independent']*n+['open']*(4-n),True).ratio, 1)
                self.assertEqual(score(['independent']*4,True).ratio, 1)

    def test_release_map_all_grades(self):
        by_grade = defaultdict(list)
        path = Path(__file__).resolve().parents[2] / 'specs/exercises/grades-5-10.md'
        for line in path.read_text(encoding='utf8').splitlines():
            if line.startswith('| ') and '@' in line:
                grade,subject,_,_,vid,_,_,code,_ = map(str.strip,line.strip('|').split('|'))
                by_grade[grade].append(task(vid,code,subject))
        self.assertEqual(sum(map(len,by_grade.values())),150)
        codes = set()
        for grade, tasks in by_grade.items():
            facts = {(t['version_id'],next(iter(t['skills']))):'independent' for t in tasks}
            self.assertEqual(len(facts),len(tasks))
            for reported in (True,False):
                data = projection(tasks, facts, reported)
                self.assertEqual(data['average_mastery'],100)
                self.assertTrue(all(x['average_mastery']==100 for x in data['subjects']))
                self.assertEqual(data['mastered_skill_count'],len(data['skills']))
                for skill in data['skills']:
                    codes.add(skill['code'])
                    self.assertEqual(skill['mastery'],100)
                    if skill['code']=='equation_balance':
                        self.assertEqual((grade,len(skill['links'])),('7',4))
                        self.assertEqual([x['points'] for x in skill['links']],[25]*4)
        self.assertEqual(len(codes),50)
