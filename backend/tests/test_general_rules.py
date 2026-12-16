"""General diagnostics and foundation selection."""
import unittest
from backend.adaptive_practice.rules import GRADES, LEGACY, VERSION, diagnostic_errors, eligible, ordered, recommend, stop


def task(g, k, d=2):
    return dict(grade=g, skill=k, difficulty=d, code=f'{k}{g}', version=1, recent=False)


class GeneralRules(unittest.TestCase):
    def test_grade_coverage_then_clarification(self):
        for selected in GRADES:
            pool = [task(g, k) for g in [selected, *sorted(set(GRADES)-{selected})] for k in ('a', 'b', 'c')]
            items = []
            for n in range(10):
                picked = ordered(pool, {'b': {'a'}}, {}, items)[0]
                pool.remove(picked)
                items.append(dict(picked, result='wrong' if picked['grade']==7 else 'correct'))
                if n == 5:
                    self.assertEqual(set(GRADES), {i['grade'] for i in items})
                    self.assertIsNone(recommend(items))
                if n == 6:
                    self.assertEqual(picked['grade'], 7)
                    self.assertEqual(recommend(items), 7)
            self.assertEqual(stop(items, None), 'LIMIT_REACHED')

    def test_no_inference_from_help_or_missing_coverage(self):
        items = [dict(grade=g, result='wrong') for g in GRADES]
        self.assertIsNone(recommend(items))
        for result in ('help', 'unavailable', 'unsupported'):
            self.assertIsNone(recommend(items+[dict(grade=5, result=result)]))
            self.assertIsNone(recommend([dict(grade=5, result='wrong')]*2+[dict(grade=6,result=result)]))
        self.assertIsNone(recommend([]))

    def test_confirmed_skip_only_counts_in_new_diagnostics(self):
        items = [dict(grade=g, skill=str(g), result='wrong' if g==7 else 'correct') for g in GRADES]
        items.append(dict(grade=7, skill='other', result='skip'))
        self.assertEqual(recommend(items, VERSION), 7)
        self.assertIsNone(recommend(items, LEGACY))
        self.assertEqual(diagnostic_errors(items, LEGACY)[7], 1)
        self.assertEqual(diagnostic_errors(items, VERSION)[7], 2)
        skipped = [dict(i, result='skip') for i in items]
        self.assertIsNone(recommend(skipped, VERSION))
        self.assertEqual(sum(diagnostic_errors(skipped, VERSION).values()), len(items))
        self.assertFalse(diagnostic_errors(skipped, LEGACY))

    def test_skip_triggers_clarification_only_in_v2(self):
        items = [dict(grade=g, skill='s', result='skip' if g==8 else 'help' if g==5 else 'correct') for g in GRADES]
        pool = [task(5,'a'), task(8,'b')]
        self.assertEqual(ordered(pool, {}, {}, items, policy=VERSION)[0]['grade'], 8)
        self.assertEqual(ordered(pool, {}, {}, items, policy=LEGACY)[0]['grade'], 5)
        self.assertEqual(diagnostic_errors(items, VERSION)[8], 1)
        self.assertEqual(diagnostic_errors(items, LEGACY)[8], 0)

    def test_gate_is_completion_only(self):
        for n in range(5):
            group = [dict(done=i<n, topic=i, mastery=100, reported=True) for i in range(4)]
            self.assertEqual(eligible(group, ['a','b']), n==4)
        self.assertFalse(eligible([], ['a','b']))
        self.assertFalse(eligible([dict(done=True)], ['a']))
        self.assertTrue(eligible([dict(done=True, mastery=0)], ['a','b']))

    def test_fresh_depth_and_difficulty(self):
        graph = {'t':{'b'}, 'b':{'a'}, 'a':{'z'}}
        pool = [task(5,k) for k in 'zabt'] + [task(6,'a',1), task(7,'a',4), dict(task(8,'a'),recent=True)]
        self.assertEqual([x['grade'] for x in ordered(pool,graph,{},[],'t')],[5,6,5])
        self.assertEqual(ordered(pool,graph,{'b':(20,50,'WEAK')},[],'t')[0]['skill'],'b')
        self.assertEqual(ordered(pool,graph,{'a':(100,80,'MASTERED')},[],'t')[0]['skill'],'b')
        self.assertEqual(ordered([],graph,{},[],'t'),[])

    def test_two_or_three(self):
        ok = dict(result='correct')
        self.assertIsNone(stop([ok], 't'))
        self.assertEqual(stop([ok,ok], 't'),'SUCCESS')
        for result in ('skip','wrong','help','unsupported'):
            other = dict(result=result)
            self.assertIsNone(stop([other,ok], 't'))
            self.assertEqual(stop([other,ok,ok], 't'),'SUCCESS')
            self.assertEqual(stop([ok,other,ok], 't'),'LIMIT_REACHED')

    def test_return_after_archive(self):
        from backend.adaptive_practice.bank import Bank
        bank = Bank.__new__(Bank)
        bank.topics = {1: {'url': '/materials/lesson'}}
        bank.sections = {2}
        origin = dict(topic=1, section=2, parent='/materials?section=part', grade=6)
        self.assertEqual(bank.back(origin), '/materials/lesson')
        bank.topics.clear()
        self.assertEqual(bank.back(origin), origin['parent'])
        bank.sections.clear()
        self.assertEqual(bank.back(origin), '/materials?grade=6-klass')
