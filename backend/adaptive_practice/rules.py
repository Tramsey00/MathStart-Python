"""Versioned diagnostic and practice rules. No persistence or knowledge writes."""
from collections import Counter
from graphlib import TopologicalSorter

GRADES = range(5, 11)
LEGACY = 'general-v1'
PREVIOUS = 'general-v2'
VERSION = 'general-v3'


def foundations(target, graph):
    direct = graph.get(target, set())
    return {**{k: 2 for p in direct for k in graph.get(p, ())}, **dict.fromkeys(direct, 1)}


def diagnostic_errors(items, policy):
    counted = ('wrong', 'skip') if policy in (PREVIOUS, VERSION) else ('wrong',)
    return Counter(i['grade'] for i in items if i['result'] in counted)


def recommend(items, policy=VERSION):
    checked = {i['grade'] for i in items if i['result'] in ('correct', 'wrong')}
    errors = diagnostic_errors(items, policy)
    if checked == set(GRADES):
        return next((g for g in GRADES if errors[g] >= 2), None)


def stop(items, target):
    if target and len(items) >= 2 and all(i['result'] == 'correct' for i in items[-2:]):
        return 'SUCCESS'
    if len(items) >= (3 if target else 10):
        return 'LIMIT_REACHED'


def ordered(pool, graph, scores, items, target=None, *, policy=VERSION):
    counts = Counter(i['grade'] for i in items)
    skills = Counter(i['skill'] for i in items)
    errors = diagnostic_errors(items, policy)
    checked = {i['grade'] for i in items if i['result'] in ('correct', 'wrong')}
    depth = foundations(target, graph)
    ranks = {}
    for k in TopologicalSorter(graph).static_order():
        ranks[k] = 1 + max((ranks[p] for p in graph.get(k, ())), default=0)

    def priority(t):
        k, g, d = t['skill'], t['grade'], t['difficulty']
        mastery, confidence, status = scores.get(k, (0, 0, 'NOT_STARTED'))
        low = confidence < 30
        first = 2 if low else 1 if mastery < 40 else 2 if mastery < 70 else 3
        if target:
            if k not in depth or t['recent'] or d not in (first, 1 if low else first + 1):
                return
            group = 0 if status == 'WEAK' else 1 if low else 2
            key = (group, mastery if group == 0 else 0, -depth[k], k)
        else:
            group = 0 if not counts[g] else 1 if errors[g] == 1 else 2 if g not in checked else 3
            key = (group, g if group == 1 else 0, counts[g], skills[k], ranks.get(k, 1),
                   confidence, mastery, g)
        return (*key, abs(d - first), t['code'], t['version'])

    ranked = [(key, t) for t in pool if (key := priority(t)) is not None]
    return [t for _, t in sorted(ranked, key=lambda pair: pair[0])]


def eligible(group, mastered):
    return bool(group) and all(t['done'] for t in group) and not mastered
