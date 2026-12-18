"""Untrusted model proposals require independent, continuous mathematical evidence."""
from fractions import Fraction
import json
from pathlib import Path
import re

from backend.math_validation.model import LinearEquation, ParseInput
from backend.math_validation.parser import parse_batch
from backend.math_validation.validators import Form, observed_rule
from .model import RULE_TAXONOMY

ROOT = Path(__file__).parent
VERSIONS = dict(prompt='teacher-v1', schema='practice-v1', taxonomy='errors-v1')
FIELDS = {'status', 'error_type', 'error_step', 'error_fragment', 'explanation'}
TEXT = {
    'SIGN_ERROR': 'В этой строке действие выполнено с неверным знаком. Числа с противоположными знаками задают разные направления на числовой прямой. Проверь знак каждого числа и то, какое действие с ним выполняется.',
    'FRACTION_SUM': 'Ты сложил числители и знаменатели по отдельности. Знаменатель показывает размер доли, а числитель — количество таких долей. Складывать количество можно лишь для долей одного размера. Проверь, одинаковые ли доли ты считаешь.',
    'RECIPROCAL': 'В этой строке вместо деления дробей получилось их произведение. Деление показывает, сколько раз делитель помещается в делимом. При замене деления умножением нужно обратить именно делитель. Проверь результат умножением на исходный делитель.',
    'ORDER': 'В этой строке сложение выполнено раньше умножения. Без скобок умножение имеет более высокий приоритет. Проверь, какие числа относятся к произведению и какое слагаемое находится за его пределами.',
    'ARITHMETIC_ERROR': 'В записанном равенстве значения слева и справа различаются. Знак равенства означает, что обе записи дают одно число. Перепроверь действие обратной операцией.',
    'EQUATION_BALANCE': 'В этой строке равновесие между частями уравнения нарушено. Если изменить только одну часть или прибавить к частям разные числа, прежний корень уже не подойдёт. Проверь, какое число прибавлено с каждой стороны с учётом знака.',
    'LIKE_TERMS': 'При объединении слагаемых изменилось значение выражения. Складывать коэффициенты можно только при одинаковой буквенной части. Сравни буквы и их степени у объединённых слагаемых.',
    'DISTRIBUTIVE_PROPERTY': 'В строке с раскрытием скобок множитель учтён неверно. Он относится к каждому слагаемому внутри скобок. Проверь каждый получившийся член вместе с его знаком.',
    'ANSWER_MISMATCH': 'Итог последней строки отличается от записи в поле ответа. При переносе результата значение должно сохраниться. Сверь знаки и цифры в обеих записях.',
}


def categories(grade, context):
    active = True
    result = {}
    for line in (ROOT / 'errors_v1.tsv').read_text(encoding='utf8').splitlines()[1:]:
        if line.startswith('#'):
            start, pattern = line[1:].split(' ', 1)
            active = grade >= int(start) and re.search(pattern, context.lower())
        elif active:
            code, title, description, criterion = line.split('\t')
            if code != 'OTHER':
                result[code] = (title, description + '. ' + criterion)
    return result


def plain(line):
    line = re.sub(r'\\(?:left|right)|\\[,;! ]', '', line)
    line = re.sub(r'\\(?:d?frac){(-?\d+)}{(\d+)}', r'(\1/\2)', line)
    return line.replace('−', '-').replace('·', '*').replace('×', '*').replace('\\cdot', '*').strip()


def messages(context, solution, answer):
    # Reject free prose, contacts, control characters and arbitrary TeX commands.
    clean = '\n'.join(plain(line) for line in solution.split('\n'))
    if (not re.fullmatch(r'[0-9xyz+\-*/()=.,:; ^{}\n√≤≥π%]+', clean)
            or re.search(r'[xyz]{2}|(?:\d[ ().\-]*){7}', clean)
            or not re.fullmatch(r'[0-9+\-−*/(),.; ∞∪U√·\[\]]+', answer)
            or re.search(r'(?:\d[ ().\-]*){7}', answer)):
        return None
    types = categories(context['grade'], ' '.join((context['topic'], context['skill'], context['task']['statement'])))
    payload = dict(context, student=dict(solution=solution, answer=answer),
                   allowed_error_types={k: v[1] for k, v in types.items()})
    return [{'role': 'system', 'content': (ROOT / 'prompt_v1.txt').read_text(encoding='utf8')},
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}], types


def evidence(lines, key, answer, statement):
    if not 1 <= len(lines) <= 40:
        return None
    rows = [plain(line) for line in lines]
    rows = [re.sub(r'^(\d+/\d+)\s*:\s*(\d+/\d+)=', r'(\1):(\2)=', row) for row in rows]
    if any(row.count('=') != 1 for row in rows):
        return None
    if all('x' not in row for row in rows):
        parts = [side.strip() for row in rows for side in row.split('=')]
        parsed = parse_batch([ParseInput(side.replace(':', '/'), 'arithmetic_v1') for side in parts]).results
        if len(parsed) != len(parts):
            return None
        for i in range(len(rows)):
            a, b = parsed[2*i:2*i+2]
            if not a.value or not b.value:
                return None
            if a.value != b.value:
                left, right = parts[2*i:2*i+2]
                pair = re.fullmatch(r'\(?(\d+)/(\d+)\)?\s*([+:])\s*\(?(\d+)/(\d+)\)?', left)
                if pair:
                    n, d, m, q = map(int, pair.group(1, 2, 4, 5))
                    if pair[3] == '+' and right == f'{n+m}/{d+q}':
                        return i+1, 'FRACTION_SUM'
                    if pair[3] == ':' and right == f'{n*m}/{d*q}':
                        return i+1, 'RECIPROCAL'
                order = re.fullmatch(r'(\d+)\s*\+\s*(\d+)\s*\*\s*(\d+)', left)
                if order:
                    x, y, z = map(int, order.groups())
                    if right == str((x+y)*z):
                        return i+1, 'ORDER'
                if not re.fullmatch(r'-?\d+(?:[.,]\d+)?', right):
                    return None
                rule = observed_rule(a, b, Form.SCALAR)
                return i+1, RULE_TAXONOMY[rule][0].value if rule else 'ARITHMETIC_ERROR'
        return None
    root = Fraction(key.replace(',', '.'))
    parsed = parse_batch([ParseInput(row, 'algebra_linear_v1') for row in rows]).results
    if len(parsed) != len(rows) or not re.sub(r'\s+', '', rows[0]) in re.sub(r'\s+', '', plain(statement)):
        return None
    previous = None
    for i, current in enumerate(parsed):
        eq = current.value
        if not isinstance(eq, LinearEquation):
            return None
        if eq.unique_solution != root:
            if previous is None:
                return None
            rule = observed_rule(previous, current, Form.EQUATION)
            if rule:
                return i+1, RULE_TAXONOMY[rule][0].value
            old = previous.value
            if (old.left.coefficient == eq.left.coefficient and old.right.coefficient == eq.right.coefficient
                    and old.left.constant != eq.left.constant and old.right.constant != eq.right.constant
                    and 0 in (eq.left.constant, eq.right.constant)
                    and old.left.constant - eq.left.constant == eq.right.constant - old.right.constant):
                return i+1, 'SIGN_ERROR'
            return None
        previous = current
    if re.fullmatch(r'x\s*=\s*-?\d+(?:[.,/]\d+)?', rows[-1]) and Fraction(answer.replace('−', '-')) != root:
        return len(rows), 'ANSWER_MISMATCH'


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError
    return dict(pairs)


def validate(raw, types, solution, material, answer, statement):
    if type(raw) is not str or len(raw) > 4096:
        raise ValueError
    obj = json.loads(raw, object_pairs_hook=unique)
    if type(obj) is not dict or set(obj) != FIELDS:
        raise ValueError
    status = obj['status']
    if status == 'unrecognized' and all(obj[k] is None for k in FIELDS - {'status'}):
        return None
    code, step, fragment, explanation = (obj[k] for k in ('error_type', 'error_step', 'error_fragment', 'explanation'))
    lines = solution.split('\n')
    if (type(code) is not str or code not in types or code not in TEXT
            or status != ('answer_mismatch' if code == 'ANSWER_MISMATCH' else 'error_found')
            or type(fragment) is not str or not 1 <= len(fragment.strip()) <= 180
            or type(explanation) is not str or not 30 <= len(explanation) <= 1200
            or not re.fullmatch(r'[А-Яа-яЁё ,.!?«»—–-]+', explanation)
            or not 3 <= len(re.findall(r'[.!?](?: |$)', explanation)) <= 6
            or any(s.casefold() in explanation.casefold() for s in [material['answer'], *material['steps']])):
        raise ValueError
    if step is None and len(lines) == 1:
        step = 1
    if status == 'error_found' and any(fragment == s.strip() for s in material['steps']):
        raise ValueError
    if (type(step) is not int or not 1 <= step <= len(lines) or fragment != lines[step-1].strip()
            or evidence(lines, material['answer'], answer, statement) != (step, code)):
        raise ValueError
    explanation = TEXT[code]
    if code == 'SIGN_ERROR' and 'x' in fragment and step > 1 and all(
            'x' in line for line in lines[step-2:step]) and re.search(r'[+-]', plain(fragment).split('=')[-1]):
        explanation = ('При переносе слагаемого в этой строке получился неверный знак. '
                       'Перенос — это сокращённая запись одного и того же действия с обеими частями уравнения. '
                       'Чтобы слагаемое исчезло, к нему прибавляют противоположное число. '
                       'Проверь, применил ли ты это же действие к другой части.')
    # Never render generated prose or echo a correct final line.
    return dict(status=status, error_type=code, title=types[code][0], error_step=step,
                error_fragment=None if status == 'answer_mismatch' else fragment, explanation=explanation)
