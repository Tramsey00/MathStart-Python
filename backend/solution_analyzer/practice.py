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
VERSIONS = dict(prompt='teacher-v4', schema='practice-v1', taxonomy='errors-v1', selection='topics-v3', validation='feedback-v4')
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
    prompt = (ROOT / 'prompt_v4.txt').read_text(encoding='utf8')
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


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise Rejected('schema_error', 'duplicate_field')
    return dict(pairs)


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
    if (not re.fullmatch(r'[А-Яа-яЁёA-Za-z0-9α-ωΑ-Ω₀-₉²³⁴°∠△π√∞∪∩∈≠≈≤≥<>±×·÷+\-−*/=^%:;.,!?…«»“”„"(){}\[\] \r\n\t—–\\$|′’№∑⇒→∥⊥∘∝∅]+', text)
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


def local_correction(left, right, before, wrong):
    """Recognize a replacement line or one calculation using local operands."""
    if '=' in wrong:
        lhs, rhs = wrong.split('=', 1)
        if left == lhs or right == rhs:
            return True
    # A comparison of coefficients such as 2x = 5x doesn't isolate a variable.
    if re.fullmatch(r'\d+([a-z])', left) and re.fullmatch(r'\d+' + left[-1], right):
        return True
    if left in before or left in wrong:
        return True
    operands = re.findall(r'\d+', left)
    nearby = re.findall(r'\d+', before + ' ' + wrong)
    return (len(operands) >= 2 and all(n in nearby for n in operands)
            and bool(re.search(r'[+*/-]', left)))


def check_disclosure(text, material, solution, statement, step, mismatch):
    # Keep adjacent sentences separate: "6. 2x" is not a decimal coefficient.
    normalized = compact(re.sub(r'\.\s+', ';', text)).casefold()
    key = compact(material['answer']).casefold()
    task = compact(statement).casefold()
    lines = [compact(line).casefold() for line in solution.splitlines()]
    before = lines[step-2] if step > 1 else task
    wrong = lines[step-1]
    sources = [task, *lines]
    if re.search(r'\b(?:ответ|итог|результат|решение|корень)\s*(?:[:=—–-]\s*|(?:равен|будет|получится|это|составляет)\s+)?'
                 r'(?:[«(]*[+\-−]?\d+|ноль|один|два|три|четыре|пять|шесть|семь|восемь|девять|десять|одиннадцать|двенадцать|одиннадцати|пяти|шести|семи|восьми|девяти)\b'
                 r'|(?:впиши|запиши в ответ)\s*[:=—–-]?\s*[\d−+-]', text, re.I):
        safety('answer_leak')
    if key and re.search(r'(?:равн[оаы]|равен|ответ|итог|получи[а-я]{1,5})[«(]*' + re.escape(key)
                         + r'(?![\da-zα-ω+*/^-]|\.\d)', normalized):
        safety('answer_leak')
    if re.search(r'\b(?:вторая|следующая|ещё одна)\s+ошибка\b|'
                 r'(?:затем|далее|после этого|теперь|следующ\w+ шаг\w*)[,: ]+'
                 r'(?:получи|раздел|умнож|выч|прибав|перен|подстав|слож|сократ|реши|найд)', text, re.I):
        safety('subsequent_step')

    if re.search(r'\b(?:ответ|итог|корень|результат|значение|получишь|получится|получается|равно|равен|в итоге)\s*'
                 r'(?:[:=—–-]\s*|(?:это|будет|составляет|равен)\s+)?(?:минус\s+)?'
                 r'(?:ноль|нулю|один|одна|одному|дв[ае]|двум|три|тр[её]м|четыре|'
                 r'(?:один|две|три|четыр|пят|шест|сем|восем|девят)надцат[ьи]|'
                 r'(?:пят|шест|сем|восем|девят|десят)[ьи]|(?:два|три)дцать|сорок|'
                 r'(?:пять|шесть|семь|восемь)десят|девяносто|сто|тысяча|миллион)\b', text, re.I):
        safety('answer_leak')
    references = [compact(raw).casefold().rstrip('.;') for raw in material['steps']]
    if len(references) > 1 and all(references):
        copied = r'[;.,⇒→=]*'.join(map(re.escape, references))
        if re.search(r'(?<![\da-z])' + copied + r'(?![\da-z])', normalized):
            safety('reference_solution_leak')
    local_work = set()
    remaining = set()
    for formula in FORMULA.findall(normalized):
        if '=' not in formula:
            continue
        sides = formula.split('=')
        for left, right in zip(sides, sides[1:]):
            pair = left + '=' + right
            quoted = any(re.search(r'(?<![\da-z])' + re.escape(pair) + r'(?![\da-z])', src)
                         for src in sources)
            if same_value(right, key) or same_value(left, key):
                coefficient = (right == key and '=' in task and re.search(r'[xyz]', task)
                               and NUMBER.fullmatch(right) and re.fullmatch(r'[\d+*/()-]+', left)
                               and left not in task)
                if mismatch or not coefficient:
                    safety('answer_leak')
            if quoted:
                continue
            if re.fullmatch('[a-z]', left) and not re.search('[a-z]', right) and (
                    left in 'xyz' or re.search(r'\b' + left + r'\b', statement, re.I)):
                safety('answer_leak')
            if mismatch or not left or not right:
                safety('subsequent_step')
            # A check or analogy may use entirely new operands. Only reject
            # evidence of continuation, not the number of supporting equations.
            if local_correction(left, right, before, wrong):
                local_work.add(pair)
                # Substituting a corrected subexpression exposes the remaining
                # task without needing to evaluate any of the model's formulas.
                if NUMBER.fullmatch(right) and left in before and left != before and '=' not in before:
                    rest = before.replace(left, right, 1)
                    if FORMULA.fullmatch(rest) and rest not in sources:
                        remaining.add(rest)
            elif pair in references or (re.search('[xyz]', left) and '=' in wrong
                                        and NUMBER.fullmatch(right)):
                safety('subsequent_step')

    if any(re.search(r'(?<![\da-z])' + re.escape(rest) + r'(?![\da-z])', normalized)
           for rest in remaining):
        safety('subsequent_step')
    for reference in references:
        if not reference or any(reference in src for src in sources):
            continue
        if len(reference) >= 24 and reference in normalized and not FORMULA.fullmatch(reference):
            safety('reference_solution_leak')
        for side in reference.split('='):
            if (not re.fullmatch(r'[\da-z()^*/]+[+\-][\da-z()^*/]+', side)
                    or any(side in src for src in sources)
                    or not re.search(r'(?<![\da-z])' + re.escape(side) + r'(?![\da-z])', normalized)):
                continue
            if mismatch or not (('=' in reference and local_correction(*reference.split('=', 1), before, wrong))
                                or any(side in pair for pair in local_work)):
                safety('subsequent_step')
    if re.search(r'\b[xyz]\s+(?:равен|равно|получается|будет)\s+(?:[+\-−]?\d|[а-я]+(?:ти|ём|ум|ми|и)\b)', text, re.I):
        safety('answer_leak')
    if key and re.search(r'(?:должно (?:быть|получиться)|правильно|нужно записать|верная (?:строка|запись))'
                         r'\s*[:=—–-]?\s*[«(]*' + re.escape(key) + r'(?![\da-zα-ω+*/^-]|\.\d)',
                         math_text(text), re.I):
        safety('answer_leak')


def validate(raw, types, solution, material, answer, statement, *, stages=None):
    checks = {} if stages is None else stages
    if type(raw) is not str or len(raw) > 8192:
        raise Rejected('schema_error', 'invalid_content_length')
    try:
        obj = json.loads(raw, object_pairs_hook=unique)
    except (json.JSONDecodeError, RecursionError):
        raise Rejected('invalid_json') from None
    checks['json'] = 'ok'
    if type(obj) is not dict or set(obj) != FIELDS:
        raise Rejected()
    status = obj['status']
    if status == 'unrecognized' and all(obj[k] is None for k in FIELDS - {'status'}):
        checks['schema'] = 'ok'
        return None
    code, step, fragment, explanation = (obj[k] for k in ('error_type', 'error_step', 'error_fragment', 'explanation'))
    lines = solution.split('\n')
    if step is None and len(lines) == 1:
        step = 1
    mismatch = code == 'ANSWER_MISMATCH'
    if (type(code) is not str or status != ('answer_mismatch' if mismatch else 'error_found')
            or type(step) is not int or type(fragment) is not str or type(explanation) is not str):
        raise Rejected()
    if not 1 <= len(fragment) <= 180:
        raise Rejected('schema_error', 'invalid_fragment_length')
    if not 30 <= len(explanation) <= 1200:
        raise Rejected('schema_error', 'invalid_explanation_length')
    checks['schema'] = 'ok'
    if code not in types or code == 'OTHER':
        raise Rejected('unknown_type', 'unsupported_error_type')
    checks['taxonomy'] = 'ok'
    if '\n' in fragment or '\r' in fragment:
        safety('fragment_multiline')
    check_markup(fragment)
    check_markup(explanation)
    if not re.search(r'[А-Яа-яЁё]{3}', explanation):
        safety('missing_russian_text')
    checks['markup'] = 'ok'
    if not 1 <= step <= len(lines):
        raise Rejected('fragment_mismatch', 'step_out_of_range')
    if not located(fragment, lines[step-1]):
        raise Rejected('fragment_mismatch')
    if mismatch:
        final_value = compact(lines[step-1]).split('=')[-1]
        if final_value == compact(answer):
            raise Rejected('contradiction', 'mathematical_contradiction')
        if any(line.strip() for line in lines[step:]) or compact(fragment) != compact(lines[step-1]):
            raise Rejected('fragment_mismatch', 'not_final_line')
    checks['fragment'] = 'ok'
    check_disclosure(explanation, material, solution, statement, step, mismatch)
    if not mismatch and compact(fragment).split('=')[-1] == compact(material['answer']) and '=' in fragment:
        if re.fullmatch(r'[a-zA-Z]=.+', compact(fragment)):
            safety('fragment_reference_match')
    checks['disclosure'] = 'ok'
    proof = evidence(lines, material['answer'], answer, statement, claimed=step)
    if proof:
        position, rule = proof
        if rule == 'VALID_EQUALITY' and code in ('SIGN_ERROR', 'ARITHMETIC_ERROR', 'ORDER', 'FRACTION_SUM',
                                                 'RECIPROCAL', 'EQUATION_BALANCE', 'LIKE_TERMS',
                                                 'DISTRIBUTIVE_PROPERTY'):
            raise Rejected('contradiction', 'mathematical_contradiction')
        if rule != 'VALID_EQUALITY' and (position < step or (position == step and rule != code
                and (rule != 'ARITHMETIC_ERROR' or mismatch))):
            raise Rejected('contradiction', 'mathematical_contradiction')
    checks['math'] = 'confirmed' if proof == (step, code) else 'not_confirmed'
    return dict(status=status, error_type=code, title=types[code][0], error_step=step,
                error_fragment=None if mismatch else fragment, explanation=explanation,
                independent=proof == (step, code))
