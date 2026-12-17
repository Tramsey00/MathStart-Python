"""Assessment adapter for session-owned variants of the ordinary retry bank."""
from uuid import uuid4

from backend.infrastructure.http import transport as wire
from backend.math_validation.bank_answers import normalize
from backend.users.rate_limits import admit_assessment_action
from .attempts import conflict
from .practice_review import ReviewInput, evaluate_retry_review, substantive_document


def assess(db, owner, key, item, body):
    history = item['submissions']
    revision = body['answer_revision']
    if 1 <= revision <= len(history):
        if history[revision-1]['request'] != body:
            raise conflict()
        return
    if revision != len(history)+1 or (history and history[-1]['correct']):
        raise conflict()
    exercise = item['exercise']
    form = exercise['answer_form']
    document = body.get('solution')
    with_work = exercise['practice_kind'] == 'ANSWER_AND_SOLUTION'
    if document is not None and (not with_work or revision != 2 or not substantive_document(document)):
        raise wire.invalid()
    try:
        actual = normalize(form, body['answer'])
    except ValueError:
        raise wire.invalid() from None
    admit_assessment_action(db, owner, 'submit_attempt', key)
    correct = actual == normalize(form, item['answer'])
    receipt = dict(id=str(uuid4()), request=body, correct=correct)
    if not correct and revision == 2:
        if document:
            receipt['review'] = evaluate_retry_review(ReviewInput(exercise['statement'], item['answer'], document))
        item['revealed'] = True
    history.append(receipt)


def submitted(item):
    history = item['submissions']
    last = history[-1] if history else {}
    request = last.get('request', {})
    correct = last.get('correct', False)
    shown = item.get('revealed', False)
    review = history[1].get('review') if shown else None
    state = dict(answer_revision=len(history), solution_revision=0, answer=request.get('answer', ''),
                 solution=request.get('solution') or {'version': 1, 'paragraphs': []},
                 confirmation_id=last['id'] if correct else None,
                 answer_result=('CORRECT' if correct else 'WRONG') if history else None,
                 solution_result=review, wrong_count=len(history)-int(correct), revealed=shown,
                 revealed_without_work=shown and not review and item['exercise']['practice_kind']=='ANSWER_AND_SOLUTION',
                 completed_after_reveal=shown and correct)
    if shown:
        state['answer_help'] = {'revealed': dict(answer=item['answer'], steps=item['steps'])}
    return dict(state=state, next_answer_revision=len(history)+1, next_solution_revision=1)


def outcome(item):
    history = item['submissions']
    if not history:
        return None
    if item.get('revealed'):
        return 'revealed'
    if not history[-1]['correct']:
        return 'wrong'
    return 'hinted' if item.get('hint_used') else 'independent'
