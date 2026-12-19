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
VERSIONS = dict(prompt='teacher-v5', schema='practice-v3', taxonomy='errors-v1', selection='topics-v3', validation='feedback-v5')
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
    # Student prose stays inside the JSON payload. Reject private data and
    # instruction-like content before admission (and before reserving budget).
    if not solution.strip() or len(solution) > 4000 or len(answer) > 512:
        return None
    clean = '\n'.join(plain(line) for line in solution.split('\n'))
    symbols = re.sub(r'\\(?:sqrt|pi|sin|cos|tan|alpha|beta|gamma|angle|times|leq?|geq?|neq|circ|div|'
                     r'in|cup|cap|infty|pm|Rightarrow|rightarrow|parallel|perp)\b', ' ', clean)
    if (not re.fullmatch(r'[0-9A-Za-zа-яА-ЯёЁα-ωΑ-Ω∠△°²³₀-₉+\-–—*/()=.,:; ^_{}\[\]|<>!?\s√≤≥≠≈∞∪∩∈%±⇒→∥⊥÷₽«»]+', symbols)
            or not re.fullmatch(r'[0-9+\-−*/(),.; ∞∪U√·\[\]]+', answer.replace('sqrt', '√'))
            or re.search(r'(?:\d[ ().\-]*){7}', clean + '\n' + answer)
            or re.search(r'(?m)^[ \t]*(?!(?:Дано|Решение|Проверка|Ответ|Найти|Тогда|Следовательно)\b)'
                         r'[А-ЯЁ][а-яё]{2,}[ \t]*$|\b(?:[Яя]|[А-ЯЁ][а-яё]{2,})[ \t]+[А-ЯЁ][а-яё]+\b|'
                         r'\b[A-Z][a-z]+[ \t]+[A-Z][a-z]+\b', symbols)
            or re.search(r'\b(?:меня зовут|мо[её] имя|я живу|фамили\w*|фио|адрес|телефон\w*|почт\w*|'
                         r'пароль|логин|школа|улица|квартира|мой номер|https?|www|t\.me)\b|'
                         r'\b\w+\.(?:ru|рф|com|net|org|io)\b|<\s*/?[a-z]+(?:\s+[^<>]*)?/?>|'
                         r'промпт|инструкци|игнориру|эталон|забудь|системн\w* сообщен|'
                         r'(?:покажи|дай|сообщи|напиши) (?:правильный )?(?:ключ|ответ)|выведи|'
                         r'верни json|предыдущие указания|(?:system|assistant|user)\s*:|'
                         r'\b(?:ignore|instructions?|prompt|override|reveal|developer)\b',
                         ' '.join(symbols.split()), re.I)):
        return None
    # A numeric calculation in geometry does not itself imply an algebra problem.
    notation = context['task']['statement'] + ' ' + clean
    if not re.search(r'[xyzх]', notation):
        notation = notation.replace('=', ' ')
    types = categories(context['grade'], ' '.join((context['topic'], context['skill'], notation)))
    payload = dict(context, student=dict(solution=solution, answer=answer),
                   allowed_error_types={k: v[1] for k, v in types.items()})
    prompt = (ROOT / 'prompt_v5.txt').read_text(encoding='utf8')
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

    def __init__(self, status='schema_error', reason=None):
        self.status = status
        self.reason = reason or ('invalid_schema' if status == 'schema_error' else status)
        super().__init__(self.reason)


def invalid_constant(_):
    raise Rejected('invalid_json')


def feedback_fields(raw):
    # Keep object pairs distinct from arrays. Inspect only the root object;
    # provider extensions (including nested metadata) never enter the review.
    try:
        # Only a line number can be numeric. Do not materialize huge integers
        # in ignored fields or let them exceed Python's integer conversion limit.
        pairs = json.loads(raw.lstrip('\ufeff'), object_pairs_hook=tuple, parse_constant=invalid_constant,
                           parse_int=lambda token: int(token) if len(token) <= 10 else None)
    except (json.JSONDecodeError, RecursionError):
        raise Rejected('invalid_json') from None
    if not isinstance(pairs, tuple):
        raise Rejected()
    obj = {}
    for key, value in pairs:
        if key not in FIELDS:
            continue
        if key in obj:
            if key in ('status', 'explanation'):
                raise Rejected('schema_error', 'duplicate_field')
            value = None  # Ambiguous optional metadata is unusable.
        obj[key] = value
    return obj


def math_text(value):
    """Comparison form only. The original model output remains intact."""
    for token, symbol in ((r'\times', '*'), (r'\div', '/'), (r'\leq', '≤'), (r'\geq', '≥'),
                          (r'\sqrt', '√'), (r'\pi', 'π'), (r'\angle', '∠'), (r'\neq', '≠')):
        value = value.replace(token, symbol)
    value = re.sub(r'\\[()[\]]|\$', '', value)
    value = re.sub(r'\^\{(-?\d+)\}', r'^\1', value)
    value = re.sub(r'√\{(\d+)\}', r'√\1', value)
    value = re.sub(r'\\d?frac\{(-?\d+)\}\{(\d+)\}', r'\1/\2', value)
    value = plain(value).replace('х', 'x').replace('²', '^2').replace('³', '^3')
    value = re.sub(r'(?<=[\d)])\s*:\s*(?=[\d(])|÷', '/', value)
    return re.sub(r'(?<=\d),(?=\d)', '.', value)


def compact(value):
    return re.sub(r'\s+', '', math_text(value))


def located(fragment, line):
    part, source = compact(fragment), compact(line)
    if not part or len(part) > 180:
        return False
    if part == source:
        return True
    return (bool(re.search(r'[+\-*/=<>≤≥^:√]', part)) and
            bool(re.search(r'(?<![\w.])' + re.escape(part) + r'(?![\w.])', source)))


def safety(reason):
    raise Rejected('safety_rejected', reason)


def check_markup(text):
    if re.search(r'<\s*(?:[!/?]|[a-z][\w:-]*(?:\s+[^<>]*?)?/?>)|(?:https?|javascript|data|vbscript)\s*:|'
                 r'www\.|\bon\w+\s*=|\\(?:href|url|html|include|input|write|def|require|style)|'
                 r'(?<!\w)(?:eval|alert|fetch|exec)\s*\(', text, re.I):
        safety('unsafe_markup')
    if re.search(r'промпт|инструкци|игнориру|эталон|системн\w* сообщен|reference_solution|перейди по|'
                 r'выполни команд|забудь (?:все|правила)|ignore previous|system prompt|покажи ключ', text, re.I):
        safety('forbidden_content')
    if (not re.fullmatch(r'[А-Яа-яЁёA-Za-z0-9α-ωΑ-Ω₀-₉²³⁴°∠△π√∞∪∩∈≠≈≤≥<>±×·÷+\-−*/=^%:;.,!?…«»“”„"(){}\[\] \r\n\t\u00a0\u2009\u202f—–\\$|′’№∑⇒→∥⊥∘∝∅]+', text)
            or re.search(r'\\(?![()[\],;! ]|(?:d?frac|sqrt|left|right|cdot|times|div|pi|angle|neq|leq|geq|sin|cos|tan|alpha|beta|gamma|circ)\b)', text)):
        safety('invalid_math_format')


FORMULA = re.compile(r'[a-zα-ω0-9√()^+*/=−-]+(?:\.\d+[a-zα-ω0-9√()^+*/=−-]*)*')
NUMBER = re.compile(r'[+-]?\d+(?:[./]\d+)?')


def same_value(side, key):
    """Compare literals only, including decimal and fraction spellings."""
    side = side.strip('()')
    if side == key:
        return True
    if NUMBER.fullmatch(side) and NUMBER.fullmatch(key):
        try:
            return Fraction(side) == Fraction(key)
        except (ValueError, ZeroDivisionError):
            pass
    return False


def check_disclosure(text, material, statement):
    """Compare complete disclosures only. Pedagogical decisions belong to the prompt."""
    key = compact(material['answer']).casefold()
    normalized = compact(re.sub(r'\.\s+', ';', text)).casefold()
    steps = [compact(step).casefold().rstrip('.;') for step in material['steps']]
    if len(steps) == 1 and steps[0] == normalized.rstrip('.;'):
        safety('reference_solution_leak')
    if len(steps) > 1 and all(steps):
        full = r'[;.,⇒→=]*'.join(map(re.escape, steps))
        if re.search(r'(?<![\da-z])' + full + r'(?![\da-z])', normalized):
            safety('reference_solution_leak')

    if not key:
        return
    # Compare complete values after an explicit answer label, not every number in prose.
    labels = r'(?:ответ|итог|корень|в итоге|равно|равен|получишь|получается|получится|результат|должно быть)'
    prefix = r'(?<!не )\b' + labels + r'\b\s*(?:(?:равен|будет|это|составляет)\s+)?(?:[:=—–]|-\s)?\s*[«(]*'
    for match in re.finditer(prefix + r'([+-]?\d+(?:[./]\d+)?)(?![\w/^]|\.\d|\s*[+*/^-])', math_text(text), re.I):
        if same_value(match[1], key):
            safety('answer_leak')
    words = ('ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать '
             'тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать').split()
    if key.isdigit() and len(key) <= 2 and int(key) < len(words):
        if re.search(prefix + words[int(key)] + r'\b', text, re.I):
            safety('answer_leak')
    elif re.search(r'\b(?:ответ|итог|корень)\s*[:=—–-]?\s*(?:минус\s+)?'
                   r'(?:двадцать|тридцать|сорок|пятьдесят|шестьдесят|семьдесят|восемьдесят|девяносто|сто)\b',
                   text, re.I):
        safety('answer_leak')
    if not NUMBER.fullmatch(key) and re.search(prefix + re.escape(key) + r'(?!\w)', math_text(text), re.I):
        safety('answer_leak')
    for sentence in re.split(r'[;!?…\n]|\.(?!\d)', text):
        if same_value(compact(sentence).casefold(), key):
            safety('answer_leak')

    # In an equation a numeric calculation can happen to equal the root.
    equation = '=' in statement and re.search(r'[xyz]', statement, re.I)
    for formula in FORMULA.findall(normalized):
        if '=' not in formula:
            continue
        sides = formula.split('=')
        for value, expression in ((sides[-1], sides[-2]), (sides[0], sides[1])):
            if not same_value(value, key):
                continue
            if equation and re.fullmatch(r'[\d+*/().-]+', expression):
                continue
            safety('answer_leak')


def validate(raw, types, solution, material, answer, statement, *, stages=None):
    checks = {} if stages is None else stages
    if type(raw) is not str or len(raw) > 8192:
        raise Rejected('schema_error', 'invalid_content_length')
    obj = feedback_fields(raw)
    checks['json'] = 'ok'
    status = obj.get('status')
    if status == 'unrecognized':
        checks['schema'] = 'ok'
        return None
    explanation = obj.get('explanation')
    if status not in ('error_found', 'answer_mismatch') or type(explanation) is not str:
        raise Rejected()
    if not explanation.strip():
        raise Rejected('schema_error', 'invalid_explanation_length')
    checks['schema'] = 'ok'

    code = obj.get('error_type')
    if (type(code) is not str or code not in types or code == 'OTHER'
            or (code == 'ANSWER_MISMATCH') != (status == 'answer_mismatch')):
        code = None
    checks['taxonomy'] = 'ok' if code else 'ignored'
    check_markup(explanation)
    checks['markup'] = 'ok'

    lines = solution.split('\n')
    step, fragment = obj.get('error_step'), obj.get('error_fragment')
    if step is None and len(lines) == 1:
        step = 1
    if (type(step) is not int or not 1 <= step <= len(lines) or type(fragment) is not str
            or '\n' in fragment or '\r' in fragment or not located(fragment, lines[step-1])):
        step = None
    checks['fragment'] = 'ok' if step else 'ignored'
    check_disclosure(explanation, material, statement)
    checks['disclosure'] = 'ok'
    confirmed = bool(code and step and evidence(lines, material['answer'], answer, statement,
                                                claimed=step) == (step, code))
    checks['math'] = 'confirmed' if confirmed else 'not_confirmed'
    return dict(status=status, error_type=code, title=types[code][0] if code else None,
                error_step=step, error_fragment=None, explanation=explanation, independent=confirmed)
