"""§10. Pure decisions over Knowledge codes and the global N012 projection."""
from dataclasses import dataclass
from decimal import Decimal
from graphlib import TopologicalSorter, CycleError

VERSION = 'adaptive-v1'


@dataclass(frozen=True)
class Candidate:
    exercise: str
    vid: str
    code: str
    version: int
    difficulty: int
    mode: str
    primary: bool
    importance: Decimal | int


def itinerary(parents, requested):
    graph = TopologicalSorter({k: sorted(parents[k]) for k in sorted(parents)})
    try:
        graph.prepare()
    except CycleError:
        # Keep independent components available. Never invent an order in a cycle.
        pass
    order = []
    while graph.is_active():
        layer = sorted(graph.get_ready())
        order.extend(k for k in layer if k in requested and k in parents)
        graph.done(*layer)
    return order[:10]


def focus(parents, scores, target):
    if target not in parents:
        return None, 'NO_CANDIDATE'
    depth = {k: 1 for k in parents[target] if k in parents and k != target}
    for k in tuple(depth):
        for p in parents[k]:
            if p in parents and p not in (k, target):
                depth.setdefault(p, 2)
    weak, uncertain = [], []
    for k, distance in depth.items():
        mastery, confidence = scores.get(k, (0, 0))
        if confidence < 30:
            uncertain.append((confidence, -distance, k))
        elif mastery < 50:
            weak.append((mastery, -distance, k))
    if weak:
        return min(weak)[2], 'WEAK_PREREQUISITE'
    if uncertain:
        return min(uncertain)[2], 'LOW_CONFIDENCE_DIAGNOSTIC'
    return target, 'TARGET'


def choose(pool, score, recent, used, reason, *, diagnostic=False, deep=False):
    mastery, confidence = score
    low = confidence < 30
    floor = 1 if mastery < 40 else 2 if mastery < 70 else 3
    levels = (2, 1) if low else (floor, floor + 1)
    eligible = [c for c in pool if (c.primary or not diagnostic) and c.difficulty in levels]
    fresh = [c for c in eligible if c.exercise not in recent and c.exercise not in used]
    if not eligible:
        return None, 'NO_CANDIDATE', []
    if not fresh:
        reason = 'REPEAT_POOL_EXHAUSTED'
    choices = fresh or eligible
    if low and any(c.difficulty == 2 for c in choices):
        choices = [c for c in choices if c.difficulty == 2]
    preferred = 'STEP_BY_STEP' if deep else 'FINAL_ANSWER'
    ranked = sorted(choices, key=lambda c: (not c.primary, -c.importance, c.mode != preferred,
                                            levels.index(c.difficulty), c.code, c.version))
    return ranked[0], reason, [c.vid for c in ranked]


def practice_exit(count, streak, target_score):
    mastery, confidence = target_score
    if count and (len(streak) >= 3 or (mastery >= 70 and confidence >= 60)):
        return 'SUCCESS'
    return 'LIMIT_REACHED' if count >= 7 else None


def streak_after(streak, vid, independent):
    if not independent:
        return []
    if vid in streak:
        streak = streak[streak.index(vid) + 1:]
    return [*streak, vid]
