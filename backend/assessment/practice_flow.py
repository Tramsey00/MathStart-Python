"""Version-bound answer checks, explicit reveal and optional post-commit analysis."""
from datetime import timedelta
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.infrastructure.http import transport as wire
from backend.infrastructure.uow import UnitOfWork
from backend.llm.selectel import PROVIDER_TIMEOUT
from backend.math_validation.bank_answers import normalize
from backend.users.rate_limits import admit_assessment_action
from backend.users.service import receipt_digest, receipt_key
from .attempt_models import action, analysis_record, attempt, event, exposure
from .attempts import conflict, snapshot_digest
from .models import version
from .practice import (MANUAL_OPERATION, PILOT_EXACT_OPERATION, PILOT_RETRY_EXACT_OPERATION, pilot_author_solution,
                       pilot_prepared_hint, pilot_wrong_count, record_pilot_reveal)
from .practice_flow_models import answer_check, solution_check, work
from .practice_review import (ReviewInput, diagnose_solution, evaluate_retry_review,
                              has_solution, simulate_review, substantive_document)
from .reads import public_rows
from .ai_run import runs
from .practice_ai import analyze
from .templates import PRACTICE_FLOW, PRACTICE_FLOWS, retry_practice


def scope(table, owner, version_id):
    return (table.c.user_id == owner, table.c.version_id == version_id)


def latest_submitted_answer(owner, version_id, *columns):
    return (sa.select(*columns).select_from(answer_check.join(attempt, attempt.c.id == answer_check.c.attempt_id)
            .outerjoin(analysis_record, analysis_record.c.attempt_id == attempt.c.id))
            .where(*scope(answer_check, owner, version_id))
            .order_by(answer_check.c.answer_revision.desc()).limit(1))


def submitted_statuses(session, owner, version_ids):
    if not version_ids:
        return {}
    outcome = analysis_record.c.result['outcome'].as_string()
    checks = answer_check.c
    ranked = sa.select(
        checks.version_id, outcome.label('outcome'),
        analysis_record.c.eligibility['reason'].as_string().label('reason'),
        sa.func.row_number().over(partition_by=checks.version_id,
                                  order_by=checks.answer_revision.desc()).label('position'),
    ).select_from(answer_check.join(attempt, attempt.c.id == checks.attempt_id)
                  .join(analysis_record, analysis_record.c.attempt_id == attempt.c.id)).where(
        checks.user_id == owner, checks.version_id.in_(version_ids),
        attempt.c.state == 'COMPLETED', outcome.in_(('WRONG', 'CORRECT'))).subquery()
    statuses = {}
    for row in session.execute(sa.select(ranked).where(ranked.c.position == 1)):
        statuses[row.version_id] = ('started' if row.outcome == 'WRONG' else
                                    'assisted' if row.reason == 'REVEAL_EXPOSURE' else 'independent')
    return statuses


def submitted_status(session, owner, version_id):
    return submitted_statuses(session, owner, [version_id]).get(version_id, 'new')


class PracticeFlow:
    def __init__(self, attempts, finalization):
        self.attempts = attempts
        self.finalization = finalization

    def version(self, uow, version_id, *, lock=False, submitted=False):
        session = uow.session
        query = sa.select(version).where(version.c.id == version_id)
        if lock:
            query = query.with_for_update(read=True)
        v = session.execute(query).one_or_none()
        if v is None or v.public_schema.get('practice_flow') not in PRACTICE_FLOWS:
            raise wire.missing()
        published = session.execute(public_rows().where(version.c.id == version_id)).first()
        if published is None:
            raise conflict('VERSION_CONFLICT')
        if submitted and v.public_schema['practice_flow'] == PRACTICE_FLOW and v.version < 3:
            raise wire.missing()
        page = self.attempts.public_page(uow, published.slug)
        if page['id'] != published.topic_id or page['page_type'] != 'topic':
            raise wire.unavailable()
        return v

    def attempt_for(self, session, owner, version_id, revision):
        return session.scalar(sa.select(answer_check.c.attempt_id).where(
            *scope(answer_check, owner, version_id), answer_check.c.answer_revision == revision))

    def state(self, session, owner, version_id):
        row = session.execute(sa.select(work).where(*scope(work, owner, version_id))).one_or_none()
        if row is None:
            return {'answer_revision': 0, 'solution_revision': 0, 'answer': '',
                    'solution': {'version': 1, 'paragraphs': []}, 'confirmation_id': None,
                    'answer_result': None, 'solution_result': None}
        exact = self.attempt_for(session, owner, version_id, row.answer_revision)
        answer_result = None
        confirmation = None
        if exact is not None:
            result = session.scalar(sa.select(analysis_record.c.result).where(analysis_record.c.attempt_id == exact))
            answer_result = result['outcome'] if result else 'PENDING'
            if answer_result == 'CORRECT':
                confirmation = str(exact)
        review = session.scalar(sa.select(solution_check.c.result).where(
            *scope(solution_check, owner, version_id), solution_check.c.answer_revision == row.answer_revision,
            solution_check.c.solution_revision == row.solution_revision)) if confirmation else None
        return {'answer_revision': row.answer_revision, 'solution_revision': row.solution_revision,
                'answer': row.answer, 'solution': row.solution, 'confirmation_id': confirmation,
                'answer_result': answer_result, 'solution_result': review}

    def submitted_state(self, session, owner, version_id, *, staged=False):
        exact = session.execute(latest_submitted_answer(
            owner, version_id, answer_check.c.answer_revision, attempt.c.id, attempt.c.draft,
            analysis_record.c.result, analysis_record.c.eligibility,
        )).one_or_none()
        solution = session.execute(sa.select(solution_check).where(*scope(solution_check, owner, version_id))
            .order_by(solution_check.c.solution_revision.desc(), solution_check.c.answer_revision.desc())
            .limit(1)).one_or_none()
        outcome = (exact.result['outcome'] if exact.result else 'PENDING') if exact else None
        diagnostic = exact.result.get('practice_feedback') if outcome == 'WRONG' else None
        if staged:
            revealed = session.scalar(sa.select(exposure.c.revealed_at).where(
                *scope(exposure, owner, version_id))) is not None
            material = pilot_author_solution(session, version_id) if revealed else None
            wrong_count = pilot_wrong_count(session, owner, version_id)
            diagnostic = diagnostic or {}
            needs_solution = wrong_count >= 2 and diagnostic.get('needs_solution') and not revealed
            matched = solution if exact and solution and solution.answer_revision == exact.answer_revision else None
            snapshot = exact.draft['payload'] if exact else {}
            document = matched.document if matched else snapshot.get('solution')
            review = matched.result if matched else diagnostic.get('review')
            attached = sa.select(answer_check.c.attempt_id).where(*scope(answer_check, owner, version_id))
            without_work = revealed and session.scalar(sa.select(sa.exists().where(
                analysis_record.c.attempt_id.in_(attached),
                analysis_record.c.result['practice_feedback']['revealed_without_work'].as_boolean().is_(True),
            )))
            if revealed and not without_work and review is None:
                saved_review = analysis_record.c.result['practice_feedback']['review']
                review = solution.result if solution else session.scalar(sa.select(saved_review)
                    .join(attempt, attempt.c.id == analysis_record.c.attempt_id)
                    .where(analysis_record.c.attempt_id.in_(attached), saved_review.as_string().is_not(None))
                    .order_by(attempt.c.completed_at.desc()).limit(1))
            analysis = None
            if diagnostic.get('manual_reveal') and not revealed:
                analysis = session.scalar(sa.select(runs.c.review).where(
                    *scope(runs, owner, version_id), runs.c.attempt_id == exact.id, runs.c.status.in_(('confirmed', 'model_feedback'))))
            help_content = {'revealed': material} if material is not None else {}
            if not help_content and diagnostic.get('hint'):
                help_content = {'hint': diagnostic['hint']}
            return {
                'answer_revision': exact.answer_revision if exact else 0,
                'solution_revision': matched.solution_revision if matched else 0,
                'answer': snapshot.get('answer', ''),
                'solution': document or {'version': 1, 'paragraphs': []},
                'confirmation_id': str(exact.id) if outcome == 'CORRECT' else None,
                'answer_result': outcome,
                'solution_result': review,
                'wrong_count': wrong_count,
                **({'can_reveal': True} if diagnostic.get('manual_reveal') and not revealed else {}),
                **({'analysis': analysis} if analysis else {}),
                'revealed': revealed,
                'revealed_without_work': bool(without_work),
                'completed_after_reveal': outcome == 'CORRECT' and exact.eligibility['reason'] == 'REVEAL_EXPOSURE',
                **({'diagnosis_target': str(exact.id)} if needs_solution else {}),
                **({'answer_help': help_content} if help_content else {}),
            }
        return {
            'answer_revision': exact.answer_revision if exact else 0,
            'solution_revision': solution.solution_revision if solution else 0,
            'answer': exact.draft['payload']['answer'] if exact else '',
            'solution': solution.document if solution else {'version': 1, 'paragraphs': []},
            'confirmation_id': str(exact.id) if outcome == 'CORRECT' else None,
            'answer_result': outcome,
            'solution_result': solution.result if (outcome == 'CORRECT' or diagnostic is not None)
            and solution and solution.answer_revision == exact.answer_revision else None,
            **({'diagnosis_target': str(exact.id), 'answer_help': diagnostic} if diagnostic is not None else {}),
        }

    def analysis(self, identity, version_id, *, attempt_id=None, answer_revision=None):
        """Only read the caller's saved review or current reservation, never invoke the provider."""
        with UnitOfWork(self.attempts.engine) as uow:
            session = uow.session
            owner = self.attempts.current(session, identity)
            if attempt_id is not None:
                review = session.scalar(sa.select(runs.c.review).where(
                    *scope(runs, owner, version_id), runs.c.attempt_id == attempt_id,
                    runs.c.status.in_(('confirmed', 'model_feedback'))))
                return {'analysis': {k: review.get(k) for k in ('title', 'explanation')} if review else None}
            active = sa.select(runs.c.attempt_id).join(answer_check,
                answer_check.c.attempt_id == runs.c.attempt_id).where(
                *scope(runs, owner, version_id), *scope(answer_check, owner, version_id),
                answer_check.c.answer_revision == answer_revision, runs.c.status == 'reserved',
                runs.c.created_at > sa.func.now() - timedelta(seconds=PROVIDER_TIMEOUT))
            return {'pending': session.scalar(active) is not None}

    def get(self, identity, version_id, *, checked=None, submitted=False, completion=False):
        with UnitOfWork(self.attempts.engine) as uow:
            session = uow.session
            session.connection(execution_options={'isolation_level': 'REPEATABLE READ'})
            owner = self.attempts.current(session, identity)
            v = self.version(uow, version_id, submitted=submitted or completion)
            if completion:
                if not retry_practice(v.public_schema, v.version):
                    raise wire.missing()
                status = submitted_status(session, owner, version_id)
                return {'completed': status in ('independent', 'assisted'), 'completed_after_reveal': status == 'assisted',
                        'started': status == 'started'}
            state = (self.submitted_state(session, owner, version_id, staged=retry_practice(v.public_schema, v.version))
                     if submitted else self.state(session, owner, version_id))
            if checked is not None:
                operation, body = checked
                answer_revision = body['answer_revision']
                if operation in ('answer', 'assess'):
                    exact = self.attempt_for(session, owner, version_id, answer_revision)
                    result = session.scalar(sa.select(analysis_record.c.result).where(
                        analysis_record.c.attempt_id == exact))
                    state['check_receipt'] = {'answer_revision': answer_revision,
                        'outcome': result['outcome'] if result else 'PENDING'}
                else:
                    solution_revision = body['solution_revision']
                    result = session.scalar(sa.select(solution_check.c.result).where(
                        *scope(solution_check, owner, version_id), solution_check.c.answer_revision == answer_revision,
                        solution_check.c.solution_revision == solution_revision))
                    state['check_receipt'] = {'answer_revision': answer_revision, 'solution_revision': solution_revision,
                        **result}
            if submitted:
                revisions = session.execute(sa.select(work.c.answer_revision, work.c.solution_revision)
                    .where(*scope(work, owner, version_id))).one_or_none()
                answer_revision, solution_revision = revisions or (0, 0)
                return {'state': state, 'next_answer_revision': answer_revision + 1,
                        'next_solution_revision': solution_revision + 1}
            return state

    def mutate(self, identity, version_id, operation, body, request_id, *, submitted=False, step_guard=None):
        accepted = None
        fresh_assessment = False
        manual = False
        diagnostic_active = False
        with UnitOfWork(self.attempts.engine) as uow:
            session = uow.session
            if step_guard is not None:
                # Match Identity's User -> TargetSession lock order.
                from backend.adaptive_practice.storage import lock_owner
                lock_owner(session, identity.user_id)
            owner = self.attempts.current(session, identity)
            if step_guard is not None and not step_guard(session, owner, version_id):
                raise conflict()
            v = self.version(uow, version_id, lock=True, submitted=submitted)
            staged = retry_practice(v.public_schema, v.version)
            if operation == 'assess':
                try:
                    normalize(v.public_schema['answer_form'], body['answer'])
                except ValueError:
                    raise wire.invalid() from None
            if staged and (not submitted or operation not in ('assess', 'diagnose', 'reveal')):
                raise wire.missing()
            document = body.get('solution') if operation == 'assess' else None
            if document is not None and (not staged or not substantive_document(document)):
                raise wire.invalid()
            session.execute(insert(exposure).values(user_id=owner, version_id=v.id, max_help_level=0,
                            positive_credit_used=False).on_conflict_do_nothing())
            current_exposure = self.attempts.exposure(session, owner, v.id, lock=True)
            state = self.state(session, owner, v.id)
            current_answer = state['answer_revision']
            current_solution = state['solution_revision']
            expected_answer = body['answer_revision']
            expected_solution = body.get('solution_revision')
            if operation in ('answer', 'assess'):
                accepted = self.attempt_for(session, owner, v.id, expected_answer)
                if submitted:
                    if accepted is not None:
                        snapshot = self.attempts.owned(session, owner, accepted).draft['payload']
                        if snapshot['answer'] != body['answer'] or snapshot.get('solution') != document:
                            raise conflict()
                    else:
                        if expected_answer != current_answer + 1:
                            raise conflict()
                        if staged and state['answer_result'] in ('PENDING', 'CORRECT'):
                            raise conflict()
                        if document is not None and (
                                v.public_schema['practice_kind'] != 'ANSWER_AND_SOLUTION'
                                or current_exposure.revealed_at is not None
                                or not pilot_wrong_count(session, owner, v.id)):
                            raise conflict()
                        if not body['answer'].strip():
                            raise wire.invalid()
                        state = {**state, 'answer': body['answer'], 'answer_revision': expected_answer}
                        session.execute(insert(work).values(user_id=owner, version_id=v.id,
                            answer=state['answer'], answer_revision=expected_answer,
                            solution=state['solution'], solution_revision=current_solution)
                            .on_conflict_do_update(index_elements=[work.c.user_id, work.c.version_id],
                                set_={'answer': state['answer'], 'answer_revision': expected_answer}))
                        accepted = self.submit_answer(session, owner, v, state, identity, document)
                        fresh_assessment = True
                elif accepted is None:
                    if expected_answer != current_answer:
                        raise conflict()
                    if not state['answer'].strip():
                        raise wire.invalid()
                    accepted = self.submit_answer(session, owner, v, state, identity)
            elif operation == 'reveal':
                latest = self.submitted_state(session, owner, v.id, staged=True)
                if (not staged or latest['answer_revision'] != expected_answer
                        or not (latest.get('can_reveal') or latest.get('revealed'))):
                    raise conflict()
                if not latest.get('revealed'):
                    if pilot_author_solution(session, v.id) is None:
                        raise wire.unavailable()
                    row = self.attempts.owned(session, owner, self.attempt_for(session, owner, v.id, expected_answer))
                    record_pilot_reveal(session, row, session.scalar(sa.select(sa.func.clock_timestamp())))
            elif operation == 'diagnose':
                self.diagnose_snapshot(session, owner, v, current_solution, body)
            elif operation == 'solution':
                if submitted:
                    self.review_snapshot(session, owner, v, current_solution, body)
                else:
                    self.review(session, owner, v, state, body)
            elif expected_answer != current_answer or expected_solution != current_solution:
                raise conflict()
            else:
                changed_answer = body['answer_changed'] or state['answer'] != body['answer']
                changed_solution = state['solution'] != body['solution']
                if v.public_schema['practice_kind'] == 'ANSWER_ONLY' and body['solution']['paragraphs']:
                    raise wire.invalid()
                if changed_answer or changed_solution:
                    session.execute(insert(work).values(
                        user_id=owner, version_id=v.id,
                        answer_revision=current_answer + int(changed_answer),
                        solution_revision=current_solution + int(changed_solution),
                        answer=body['answer'], solution=body['solution'],
                    ).on_conflict_do_update(index_elements=[work.c.user_id, work.c.version_id], set_={
                        'answer_revision': current_answer + int(changed_answer),
                        'solution_revision': current_solution + int(changed_solution),
                        'answer': body['answer'], 'solution': body['solution'],
                    }))
            finalized = self.attempts.owned(session, owner, accepted) if accepted else None
            if finalized is not None and finalized.state == 'SUBMITTED':
                manual = (staged and step_guard is None and operation == 'assess' and fresh_assessment
                          and v.public_schema['practice_kind'] == 'ANSWER_AND_SOLUTION')
                if manual:
                    from backend.adaptive_practice.storage import active_diagnostic_task
                    diagnostic_active = active_diagnostic_task(session, owner, v.id)
                self.record_answer_submission(session, finalized, v, {'answer_revision': expected_answer}, request_id,
                                              pilot=operation == 'assess' and fresh_assessment,
                                              manual=manual)
            uow.commit()
        if finalized is not None and finalized.state == 'SUBMITTED':
            resumed = self.finalization.resume(identity, {'id': str(finalized.id),
                'operation_id': str(finalized.operation_id), 'snapshot_digest': finalized.snapshot_digest})
            if operation == 'assess' and resumed is False:
                raise wire.unavailable()
        if manual and document is not None and not diagnostic_active:
            try:
                analyze(self.attempts.engine, owner, version_id, accepted)
            except Exception:
                # The exact result is committed. Never log student input or provider errors.
                pass
        return self.get(identity, version_id, checked=None if operation in ('save', 'reveal') else (operation, body),
                        submitted=submitted)

    def submit_answer(self, session, owner, v, state, identity, document=None):
        admit_assessment_action(session, owner, 'submit_attempt', self.attempts.identity.security.key)
        now = session.scalar(sa.select(sa.func.clock_timestamp()))
        pk, operation_id = uuid4(), uuid4()
        payload = {'answer': state['answer']}
        if document is not None:
            payload['solution'] = document
        session.execute(attempt.insert().values(
            id=pk, user_id=owner, version_id=v.id, created_at=now, revision=1, state='STARTED',
            draft={'payload': payload, 'steps': []},
        ))
        frozen = snapshot_digest(self.attempts.owned(session, owner, pk), v, [], 2)
        session.execute(attempt.update().where(attempt.c.id == pk).values(
            state='SUBMITTED', revision=2, submitted_at=now, operation_id=operation_id, snapshot_digest=frozen))
        session.execute(answer_check.insert().values(user_id=owner, version_id=v.id,
                        answer_revision=state['answer_revision'], attempt_id=pk))
        return pk

    def record_answer_submission(self, session, row, version, body, request_id, *, pilot=False, manual=False):
        # Finalization binds its result to the operation of the frozen snapshot.
        operation = 'practice_answer'
        if pilot:
            operation = PILOT_RETRY_EXACT_OPERATION if retry_practice(version.public_schema, version.version) else PILOT_EXACT_OPERATION
        if pilot and manual:
            operation = MANUAL_OPERATION
        suffix = 'submitted/assess/' if pilot else 'answer/'
        route = f'/api/v1/practice/{row.version_id}/{suffix}'
        response = {'data': self.attempts.dto(session, row, version),
                    'meta': {'request_id': request_id, 'version': 'http-v1'}}
        created = session.scalar(insert(action).values(
            id=row.operation_id, user_id=row.user_id, version_id=row.version_id, attempt_id=row.id,
            operation=operation, key_digest=receipt_key(str(row.operation_id)),
            request_digest=receipt_digest(row.user_id, operation, route, body),
            response=response, status=202, created_at=row.submitted_at,
        ).on_conflict_do_nothing(index_elements=[action.c.id]).returning(action.c.id))
        if created is not None:
            session.execute(event.insert().values(
                id=uuid4(), attempt_id=row.id, action_id=created, type=operation,
                occurred_at=row.submitted_at, request_id=UUID(request_id),
            ))

    def diagnose_snapshot(self, session, owner, v, current_revision, body):
        answer_revision, revision = body['answer_revision'], body['solution_revision']
        document = body['solution']
        exact = self.attempt_for(session, owner, v.id, answer_revision)
        if exact is None or str(exact) != body['attempt_id']:
            raise conflict()
        outcome = session.scalar(sa.select(analysis_record.c.result).where(analysis_record.c.attempt_id == exact))
        if (v.public_schema['practice_kind'] != 'ANSWER_AND_SOLUTION' or not outcome
                or outcome['outcome'] != 'WRONG' or 'practice_feedback' not in outcome):
            raise conflict()
        previous = session.scalar(sa.select(solution_check.c.document).where(
            *scope(solution_check, owner, v.id), solution_check.c.answer_revision == answer_revision,
            solution_check.c.solution_revision == revision))
        if previous is not None:
            if previous != document:
                raise conflict()
            return
        staged = retry_practice(v.public_schema, v.version)
        state = self.submitted_state(session, owner, v.id, staged=staged)
        if revision != current_revision + 1 or state['answer_revision'] != answer_revision:
            raise conflict()
        if not substantive_document(document):
            raise wire.invalid()
        if staged and state.get('diagnosis_target') != str(exact):
            raise conflict()
        admit_assessment_action(session, owner, 'submit_attempt', self.attempts.identity.security.key)
        if staged:
            material = pilot_author_solution(session, v.id)
            if material is None:
                raise wire.unavailable()
            result = evaluate_retry_review(ReviewInput(v.statement, material['answer'], document))
            row = self.attempts.owned(session, owner, exact)
            record_pilot_reveal(session, row, session.scalar(sa.select(sa.func.clock_timestamp())))
        else:
            try:
                result = diagnose_solution(document)
            except wire.APIError as error:
                if error.status != 503:
                    raise
                result = {'outcome': 'INSUFFICIENT', 'message': 'Разбор сейчас недоступен. Попробуй ещё раз позже.'}
            if result['outcome'] == 'INSUFFICIENT':
                row = self.attempts.owned(session, owner, exact)
                prepared = pilot_prepared_hint(session, row, self.attempts.exposure(session, owner, v.id))
                if prepared is not None:
                    result['message'] = prepared
        session.execute(solution_check.insert().values(user_id=owner, version_id=v.id,
            answer_revision=answer_revision, solution_revision=revision, document=document, result=result))
        session.execute(work.update().where(*scope(work, owner, v.id))
                        .values(solution=document, solution_revision=revision))

    def review_snapshot(self, session, owner, v, current_revision, body):
        document = body['solution']
        revision = body['solution_revision']
        previous = session.scalar(sa.select(solution_check.c.document).where(
            *scope(solution_check, owner, v.id), solution_check.c.answer_revision == body['answer_revision'],
            solution_check.c.solution_revision == revision))
        if previous is not None:
            if previous != document or str(self.attempt_for(
                    session, owner, v.id, body['answer_revision'])) != body['confirmation_id']:
                raise conflict()
            return
        if revision != current_revision + 1:
            raise conflict()
        state = self.submitted_state(session, owner, v.id)
        self.review(session, owner, v, {**state, 'solution': document, 'solution_revision': revision}, body)
        session.execute(work.update().where(*scope(work, owner, v.id))
                        .values(solution=document, solution_revision=revision))

    def review(self, session, owner, v, state, body):
        key = (*scope(solution_check, owner, v.id),
               solution_check.c.answer_revision == body['answer_revision'],
               solution_check.c.solution_revision == body['solution_revision'])
        if session.scalar(sa.select(solution_check.c.result).where(*key)) is not None:
            existing = self.attempt_for(session, owner, v.id, body['answer_revision'])
            if str(existing) != body['confirmation_id']:
                raise conflict()
            return
        if (v.public_schema['practice_kind'] != 'ANSWER_AND_SOLUTION'
                or body['answer_revision'] != state['answer_revision']
                or body['solution_revision'] != state['solution_revision']
                or not state['confirmation_id'] or state['confirmation_id'] != body['confirmation_id']):
            raise conflict()
        document = state['solution']
        if not has_solution(document):
            raise wire.invalid()
        admit_assessment_action(session, owner, 'submit_attempt', self.attempts.identity.security.key)
        # The bounded local simulator runs within the lock. Its result is committed
        # with the exact pair before any response. No network call runs under this lock.
        result = simulate_review(document, 'linear-parentheses-v1')
        session.execute(solution_check.insert().values(
            user_id=owner, version_id=v.id, answer_revision=state['answer_revision'],
            solution_revision=state['solution_revision'], document=document, result=result))
