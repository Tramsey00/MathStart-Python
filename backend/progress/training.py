"""Progress-owned training events. Persisted atomically in the immutable finished run."""
from datetime import datetime
from fractions import Fraction

import sqlalchemy as sa

from backend.assessment.training_work import outcome
from backend.math_validation.bank_answers import normalize
from .bank_mastery import CREDIT

POLICY = 'training-credit-v1'


def completion_event(run, owner, run_id, at):
    items = run['items']
    if (run['policy'] != 'training-v1' or len(items) != run['planned'] or len(items) not in (2, 3)
            or len({i['vid'] for i in items}) != len(items)):
        raise ValueError('Incomplete training')
    earned = Fraction()
    for item in items:
        form = item['exercise']['answer_form']
        for revision, check in enumerate(item['submissions'], 1):
            request = check['request']
            correct = normalize(form, request['answer']) == normalize(form, item['answer'])
            if (request['answer_revision'] != revision or check['correct'] is not correct
                    or (correct and revision < len(item['submissions']))):
                raise ValueError('Invalid training submission')
        if bool(item.get('revealed')) != (len(item['submissions']) >= 2 and not item['submissions'][1]['correct']):
            raise ValueError('Invalid training disclosure')
        result = outcome(item)
        if (result not in CREDIT or dict(independent='correct', hinted='help').get(result, result) != item['result'] or item['skill'] != run['target']
                or item['grade'] != run['origin']['grade']
                or item['exercise']['skill_codes'] != [run['target']]
                or item['exercise']['exercise_version']['id'] != item['vid']):
            raise ValueError('Invalid training evidence')
        earned += CREDIT[result]
    ratio = earned / len(items)
    return dict(kind='TRAINING_COMPLETED', policy=POLICY, owner=str(owner), id=str(run_id),
                grade=run['origin']['grade'], skill=run['target'], at=at.isoformat(),
                numerator=ratio.numerator, denominator=ratio.denominator, passed=ratio >= Fraction(1, 2))


def achievements(db, owner):
    from backend.adaptive_practice.storage import runs
    awards = {}
    for rid, run in db.execute(sa.select(runs.c.id, runs.c.snapshot).where(
            runs.c.owner == owner, ~runs.c.active, runs.c.snapshot['policy'].as_string() == 'training-v1')):
        event = run.get('progress_event')
        if not event or not event['passed'] or run['end'] != 'SUCCESS':
            continue
        at = datetime.fromisoformat(event['at'])
        if completion_event(run, owner, rid, at) != event:
            raise ValueError('Training event does not match the recorded session')
        key = event['grade'], event['skill']
        awards[key] = min(at, awards.get(key, at))
    return awards
