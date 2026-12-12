"""Pilot v1 public input templates. Field metadata describes input shape only."""
from dataclasses import dataclass

from backend.math_validation.bank_answers import FORMS

PRACTICE_POLICY = "two-errors-v1"
PRACTICE_FLOW = "answer-first-v2"
RETRY_PRACTICE_FLOW = "answer-first-retry-v1"
PRACTICE_FLOWS = (PRACTICE_FLOW, RETRY_PRACTICE_FLOW)


def retry_practice(public, number):
    flow = public.get('practice_flow')
    return flow == RETRY_PRACTICE_FLOW or (flow == PRACTICE_FLOW and number >= 4)


def matches_public_contract(template, public):
    """N009 additive hint policy; text always lives in a separate reviewed bank.

    N008 templates remain reveal-only. Enabling hints requires a new reviewed
    immutable version, never patching an already published exercise.
    """
    expected = template.public_contract()
    if template.retry_flow and isinstance(public, dict) and 'practice_card' in public:
        card = public['practice_card']
        if not isinstance(card, dict) or set(card) not in ({'title'}, {'title', 'figure'}):
            return False
        expected['practice_card'] = card
    if public == expected:
        return True
    if template.practice or template.practice_kind or not isinstance(public, dict) or set(public) != set(expected) | {'hint_policy'}:
        return False
    policy = public.get('hint_policy')
    if (not isinstance(policy, dict) or policy.keys() != {'allowed', 'levels'} or policy['allowed'] is not True
            or not isinstance(policy['levels'], list) or not policy['levels']
            or any(type(n) is not int or n not in (1, 2, 3) for n in policy['levels'])
            or sorted(set(policy['levels'])) != policy['levels']):
        return False
    expected.update(allowed_help_actions=['HINT', 'REVEAL'], hint_policy=policy)
    return public == expected


@dataclass(frozen=True)
class Template:
    mode: str
    parser: str | None
    checker: str
    fields: tuple[tuple[str, str], ...] = ()
    step_type: str | None = None
    practice: bool = False
    free_solution: bool = False
    practice_kind: str | None = None
    retry_flow: bool = False
    answer_form: str = 'INTEGER'

    def public_contract(self):
        input_schema, step_schema = self.schemas()
        contract = {'input_schema': input_schema, 'step_schema': step_schema, 'parser_profile': self.parser,
                    'reveal_policy': {'allowed': True, 'confirmation_required': True},
                    'allowed_help_actions': ['REVEAL']}
        if self.practice:
            contract.update(practice_policy=PRACTICE_POLICY,
                            reveal_policy={'allowed': True, 'confirmation_required': False},
                            allowed_help_actions=[])
        if self.practice_kind:
            flow = RETRY_PRACTICE_FLOW if self.retry_flow else PRACTICE_FLOW
            contract.update(practice_flow=flow, practice_kind=self.practice_kind, answer_form=self.answer_form,
                            reveal_policy={'allowed': False, 'confirmation_required': True}, allowed_help_actions=[])
        return contract

    def schemas(self):
        fields = [{'name': name, 'label': label, 'input_type': 'math_text', 'required': True}
                  for name, label in self.fields]
        if self.free_solution:
            fields.insert(0, {'name': 'solution', 'label': 'Решение · необязательно',
                              'input_type': 'text', 'required': False})
        input_schema = {'type': 'object', 'fields': fields} if fields else None
        if not self.step_type:
            return input_schema, None
        step_schema = {
            'type': 'ordered_steps', 'allowed_step_types': [self.step_type, 'FINAL_STATEMENT'],
            'ordering': {'field': 'step_no', 'direction': 'ascending'},
        }
        if self.mode == 'STRUCTURED_SOLUTION':
            names = [name for name, _ in self.fields]
            step_schema['serialization'] = [
                {'step_type': self.step_type, 'payload_fields': names[:-1]},
                {'step_type': 'FINAL_STATEMENT', 'payload_fields': names[-1:]},
            ]
        return input_schema, step_schema


ANSWER = (('answer', 'Ответ'),)
TEMPLATES = {
    'self-check-v1': Template('SELF_CHECK', None, 'display_only'),
    'integer-final-v1': Template('FINAL_ANSWER', 'arithmetic_v1', 'integer_exact', ANSWER),
    'equation-final-v1': Template('FINAL_ANSWER', 'algebra_linear_v1', 'equation_state', ANSWER),
    'expression-final-v1': Template('FINAL_ANSWER', 'algebra_linear_v1', 'linear_expression', ANSWER),
    'arithmetic-steps-v1': Template('STEP_BY_STEP', 'arithmetic_v1', 'integer_transitions',
                                  step_type='MATH_EXPRESSION'),
    'expression-steps-v1': Template('STEP_BY_STEP', 'algebra_linear_v1', 'expression_transitions',
                                  step_type='MATH_EXPRESSION'),
    'equation-steps-v1': Template('STEP_BY_STEP', 'algebra_linear_v1', 'equation_transitions',
                                step_type='EQUATION_STATE'),
    'coordinate-move-v1': Template('STRUCTURED_SOLUTION', 'arithmetic_v1', 'coordinate_move_fields', (
        ('start', 'Начальная координата'), ('displacement', 'Перемещение со знаком'),
        ('end', 'Конечная координата'),
    ), 'STRUCTURED_FIELDS'),
    'equation-parentheses-v1': Template('STRUCTURED_SOLUTION', 'algebra_linear_v1', 'linear_parentheses_fields', (
        ('expanded_equation', 'Уравнение после раскрытия скобок'),
        ('isolated_term_equation', 'Уравнение после переноса'),
        ('solution', 'Значение x'),
    ), 'STRUCTURED_FIELDS'),
}
PRACTICE_SCHEMAS = {
    'g6_balance_01': 'practice-equation-final-v1',
    'g6_line_01': 'practice-integer-final-v1',
    'g6_linear_paren_01': 'practice-free-solution-v1',
}
TEMPLATES.update({
    PRACTICE_SCHEMAS['g6_balance_01']: Template('FINAL_ANSWER', 'algebra_linear_v1', 'equation_state',
                                               ANSWER, practice=True),
    PRACTICE_SCHEMAS['g6_line_01']: Template('FINAL_ANSWER', 'arithmetic_v1', 'integer_exact',
                                            ANSWER, practice=True),
    PRACTICE_SCHEMAS['g6_linear_paren_01']: Template('FINAL_ANSWER', 'algebra_linear_v1', 'equation_state',
                                                    ANSWER, practice=True, free_solution=True),
})
PRACTICE_V2_SCHEMAS = {
    'g6_line_01': 'practice-coordinate-v2',
    'g6_linear_paren_01': 'practice-answer-and-solution-v2',
}
TEMPLATES.update({
    PRACTICE_V2_SCHEMAS['g6_line_01']: Template(
        'FINAL_ANSWER', 'arithmetic_v1', 'integer_exact', ANSWER, practice_kind='ANSWER_ONLY'),
    PRACTICE_V2_SCHEMAS['g6_linear_paren_01']: Template(
        'FINAL_ANSWER', 'arithmetic_v1', 'integer_exact', ANSWER, practice_kind='ANSWER_AND_SOLUTION'),
})
RETRY_PRACTICE_SCHEMAS = {
    'practice-retry-answer-v1': 'ANSWER_ONLY',
    'practice-retry-solution-v1': 'ANSWER_AND_SOLUTION',
}
TEMPLATES.update({
    name: Template('FINAL_ANSWER', 'arithmetic_v1', 'integer_exact', ANSWER,
                   practice_kind=kind, retry_flow=True)
    for name, kind in RETRY_PRACTICE_SCHEMAS.items()
})
for form in FORMS:
    for name, kind in RETRY_PRACTICE_SCHEMAS.items():
        TEMPLATES[name.replace('-v1', '-' + form.lower() + '-v1')] = Template(
            'FINAL_ANSWER', 'bank-exact-v1', 'bank_exact', ANSWER,
            practice_kind=kind, retry_flow=True, answer_form=form)

DIFFICULTY_BANDS = {1: 'easy', 2: 'easy', 3: 'medium', 4: 'hard'}
