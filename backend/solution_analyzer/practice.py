"""Validate localized model feedback separately from independent evidence."""
from fractions import Fraction
import json
from pathlib import Path
import re

from backend.math_validation.model import LinearEquation, ParseInput
from backend.math_validation.parser import parse_batch
from backend.math_validation.validators import Form, observed_rule
from .model import RULE_TAXONOMY

ROOT = Path(__file__).parent
VERSIONS = dict(prompt='teacher-v3', schema='practice-v1', taxonomy='errors-v1', selection='topics-v3')
FIELDS = {'status', 'error_type', 'error_step', 'error_fragment', 'explanation'}


# Additional school vocabulary for the existing versioned groups.
TOPICS = {
    'COMMON_DENOM': 'обыкновенн|рациональн|делител|кратн|нод|нок',
    'PERCENT_BASE': 'скидк|наценк|концентрац|смес|дол[яию]',
    'DISTRIBUTIVE_PROPERTY': 'тождеств|многочлен|одночлен|множител|одз|подстанов',
    'POWER_PRODUCT': 'дискриминант|виет|√|²|³',
    'INEQUALITY_SIGN': 'промежут|совокупност',
    'AXES': 'парабол|гипербол|ординат|абсцисс|наклон|линейная зависимость',
    'INDEX': 'член ряда|рекуррент|арифметическ.+ряд',
    'TRIG_RATIO': 'радиан|четверт|единичн.+окруж|периодич|ctg|tan',
    'AREA': 'круг|радиус|диаметр|пифагор|подоби|призм|пирамид|цилиндр|куб|конус|шар|сфер|параллел|трапец|ромб|катет|гипотенуз|хорд|касательн|полигон|отрез|планиметр|стереометр|объем',
    'MODEL': 'расстояни|производительн|поезд|пешеход|автомобил|стоимост|покуп|литр|час|минут|метр|масс|килограмм|бассейн',
    'OUTCOMES': 'случайн|событи|частот|перестанов|сочетани|размещени|вариант|способ|монет|брос|данных',
}


def categories(grade, context):
    active = True
    group = None
    result = {}
    for line in (ROOT / 'errors_v1.tsv').read_text(encoding='utf8').splitlines()[1:]:
        if line.startswith('#'):
            start, pattern = line[1:].split(' ', 1)
            group = (int(start), pattern)
            continue
        code, title, description, criterion = line.split('\t')
        if group:
            minimum, pattern = group
            active = grade >= minimum and re.search(pattern + '|' + TOPICS[code], context.lower())
            group = None
        if active and code != 'OTHER':
            result[code] = (title, description + '. ' + criterion)
    return result


def plain(line):
    line = re.sub(r'\\(?:left|right)|\\[,;! ]', '', line)
    line = re.sub(r'\\(?:d?frac){(-?\d+)}{(\d+)}', r'(\1/\2)', line)
    return line.replace('−', '-').replace('·', '*').replace('×', '*').replace('\\cdot', '*').strip()


def messages(context, solution, answer, *, reasoning_mode='direct'):
    # Keep mathematical notation, reject identifiers, contacts and arbitrary commands.
    clean = '\n'.join(plain(line) for line in solution.split('\n'))
    symbols = re.sub(r'\\(?:sqrt|pi|sin|cos|tan|alpha|beta|gamma|angle|times|leq|geq|circ|div)\b', ' ', clean)
    words = re.findall(r'[a-zA-Zа-яА-ЯёЁ]+', symbols)
    if (not re.fullmatch(r'[0-9A-Za-zа-яА-ЯёЁα-ωΔ∠△°²³₀-₉+\-*/()=.,:; ^_{}\[\]|<>!\n√≤≥≠≈∞∪%]+', symbols)
            or any(not re.fullmatch(r'[A-Za-z]|[A-Z]{2,4}|sin|cos|tan|tg|ctg|sqrt|log|ln|см|мм|м|км|кг|ч|мин|с|руб|х', w)
                   for w in words)
            or not re.fullmatch(r'[0-9+\-−*/(),.; ∞∪U√·\[\]]+', answer.replace('sqrt', '√'))
            or re.search(r'(?:\d[ ().\-]*){7}', clean + '\n' + answer)):
        return None
    # A numeric calculation in geometry does not itself imply an algebra problem.
    notation = context['task']['statement'] + ' ' + clean
    if not re.search(r'[xyzх]', notation):
        notation = notation.replace('=', ' ')
    types = categories(context['grade'], ' '.join((context['topic'], context['skill'], notation)))
    payload = dict(context, student=dict(solution=solution, answer=answer),
                   allowed_error_types={k: v[1] for k, v in types.items()})
    prompt = (ROOT / 'prompt_v3.txt').read_text(encoding='utf8')
    if reasoning_mode == 'direct':
        prompt += 'Не решай задачу заново. Сверяй переходы до первой ошибки и сразу дай JSON.'
    return [{'role': 'system', 'content': prompt},
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}], types


def evidence(lines, key, answer, statement, *, claimed=None):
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
            if claimed == i+1:
                return i+1, 'VALID_EQUALITY'
        return None
    try:
        root = Fraction(key.replace(',', '.').replace('−', '-'))
    except (ValueError, ZeroDivisionError):
        return None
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
        if claimed == i+1 and i < len(rows)-1:
            return i+1, 'VALID_EQUALITY'
        previous = current
    if (re.fullmatch(r'x\s*=\s*-?\d+(?:[.,/]\d+)?', rows[-1])
            and re.fullmatch(r'[+−-]?\d+(?:/\d+)?', answer)
            and Fraction(answer.replace('−', '-')) != root):
        return len(rows), 'ANSWER_MISMATCH'
    if claimed == len(rows):
        return claimed, 'VALID_EQUALITY'


class Rejected(ValueError):
    """Fixed diagnostic codes only. No rejected text in the exception."""

    def __init__(self, reason='schema_error'):
        self.reason = reason
        super().__init__(reason)


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise Rejected()
    return dict(pairs)


def compact(value):
    """For comparison only. Never change the text saved or rendered."""
    value = plain(value).replace('х', 'x').replace('²', '^2').replace('³', '^3')
    value = re.sub(r'(?<=\d),(?=\d)', '.', value)
    return re.sub(r'\s+', '', value)


def located(fragment, line):
    part, source = compact(fragment), compact(line)
    if not part or len(part) > 180:
        return False
    if part == source:
        return True
    # Allow a subexpression, never a digit inside another number or a single token.
    return (bool(re.search(r'[+\-*/=<>≤≥^:]', part)) and
            bool(re.search(r'(?<![\w.])' + re.escape(part) + r'(?![\w.])', source)))


def safe_explanation(text, material, solution):
    if (not re.fullmatch(r'[А-Яа-яЁёA-Za-z0-9α-ωΑ-Ω₀-₉²³⁴°∠△π√∞∪∩∈≠≈≤≥<>±×·÷+\-−*/=^%:;.,!?…«»“”„"(){}\[\] \n—–\\]+', text)
            or not re.search(r'[А-Яа-яЁё]{3}', text)
            or re.search(r'<\s*[/!a-z][^<>]*>|(?:https?|javascript|data|vbscript)\s*:|www\.|'
                         r'\\(?!frac\{)|\bon\w+\s*=|промпт|инструкци|игнориру|эталон|'
                         r'системн\w* сообщен|reference_solution|перейди по|выполни команд', text, re.I)):
        return False
    # Block answer announcements (including spelled-out values), not mentions of operands.
    if re.search(r'(?:ответ|итог|результат|решение|корень)\s*(?:[:=—–-]|равен|будет|получится|это\b|\d)'
                 r'|(?:получается|получится|получим|должно быть|впиши|запиши в ответ)\s*[:=—–-]?\s*[\d−+-]',
                 text, re.I):
        return False
    normalized = compact(text).casefold()
    # Flatten TeX fractions only for comparison with the private answer.
    normalized = re.sub(r'\((-?\d+/\d+)\)', r'\1', normalized)
    if re.search(r'(?:верный|правильный|искомый)\s+(?:ответ|результат)\s+\S+|'
                 r'(?:ответ|итог|корень)\s+(?:это|будет|составляет|получается)\b|'
                 r'(?:ответ|итог|корень)\s+(?:ноль|один|два|три|четыре|пять|шесть|семь|восемь|девять|десять)\b',
                 text, re.I):
        return False
    key = compact(material['answer']).casefold()
    if any(len(step) >= 4 and step in normalized
           for step in (compact(s).casefold().rstrip('.;') for s in material['steps'])):
        return False
    if key and re.search(r'(?:=|равн[оаы]|равен|ответ|итог|получи[а-я]{1,5})[«(]*' + re.escape(key)
                         + r'(?![\da-zα-ω+*/^-])', normalized):
        return False
    # A new evaluated equality can give away a corrected intermediate step.
    for match in re.finditer(r'([A-Za-z0-9α-ω²³+\-*/^().]+=[+-]?\d+(?:[./]\d+)?)(?![\da-zA-Zα-ω+\-*/^])',
                             compact(text)):
        if match[1] not in compact(solution):
            return False
    return True


def validate(raw, types, solution, material, answer, statement):
    if type(raw) is not str or len(raw) > 8192:
        raise Rejected()
    try:
        obj = json.loads(raw, object_pairs_hook=unique)
    except (json.JSONDecodeError, RecursionError):
        raise Rejected('invalid_json') from None
    if type(obj) is not dict or set(obj) != FIELDS:
        raise Rejected()
    status = obj['status']
    if status == 'unrecognized' and all(obj[k] is None for k in FIELDS - {'status'}):
        return None
    code, step, fragment, explanation = (obj[k] for k in ('error_type', 'error_step', 'error_fragment', 'explanation'))
    lines = solution.split('\n')
    if step is None and len(lines) == 1:
        step = 1
    mismatch = code == 'ANSWER_MISMATCH'
    if type(code) is str and (code not in types or code == 'OTHER'):
        raise Rejected('unknown_type')
    if (type(code) is not str
            or status != ('answer_mismatch' if mismatch else 'error_found')
            or type(step) is not int
            or type(fragment) is not str or not 1 <= len(fragment) <= 180
            or type(explanation) is not str or not 30 <= len(explanation) <= 1200):
        raise Rejected()
    if ('\n' in fragment or '\r' in fragment or re.search(r'<[^>]+>', fragment)
            or not safe_explanation(explanation, material, solution)):
        raise Rejected('safety_rejected')
    if not 1 <= step <= len(lines) or not located(fragment, lines[step-1]):
        raise Rejected('fragment_mismatch')
    if mismatch:
        final_value = compact(lines[step-1]).split('=')[-1]
        if final_value == compact(answer):
            raise Rejected('contradiction')
        if any(line.strip() for line in lines[step:]) or compact(fragment) != compact(lines[step-1]):
            raise Rejected('fragment_mismatch')
    elif any(compact(fragment) == compact(s) for s in material['steps']):
        raise Rejected('safety_rejected')
    proof = evidence(lines, material['answer'], answer, statement, claimed=step)
    if proof:
        position, rule = proof
        if rule == 'VALID_EQUALITY' and code in ('SIGN_ERROR', 'ARITHMETIC_ERROR', 'ORDER', 'FRACTION_SUM',
                                                 'RECIPROCAL', 'EQUATION_BALANCE', 'LIKE_TERMS',
                                                 'DISTRIBUTIVE_PROPERTY'):
            raise Rejected('contradiction')
        if rule != 'VALID_EQUALITY' and (position < step or (position == step and rule != code
                and (rule != 'ARITHMETIC_ERROR' or mismatch))):
            raise Rejected('contradiction')
    return dict(status=status, error_type=code, title=types[code][0], error_step=step,
                error_fragment=None if mismatch else fragment, explanation=explanation,
                independent=proof == (step, code))
