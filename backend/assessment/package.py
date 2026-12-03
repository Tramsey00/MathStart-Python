"""Validate the whole pilot package before opening a write transaction."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re

from backend.infrastructure.json_input import decode_json
from backend.knowledge.graph import PILOT_CODES_DIGEST

from .checker_spec import (
    CheckerSpecError, split_equation_spec, template_validation_spec, validate_equation_references,
)
from .templates import DIFFICULTY_BANDS, PRACTICE_SCHEMAS, PRACTICE_V2_SCHEMAS, TEMPLATES

NUMBER_LINE = 'polozhitelnye-i-otriczatelnye-chisla-opredelenie-koordinatnoj-pryamoj'
ADDITION = 'algebraicheskaya-summa-raczionalnyh-chisel-s-raznymi-znakami'
MULTIPLICATION = 'umnozhenie-i-delenie-raczionalnyh-chisel'
EXPRESSIONS = 'uproshhenie-vyrazhenij-raskrytie-skobok'
EQUATIONS = 'reshenie-linejnyh-uravnenij'
TOPICS = {
    NUMBER_LINE: 'racionalnye-chisla',
    ADDITION: 'racionalnye-chisla',
    MULTIPLICATION: 'racionalnye-chisla',
    EXPRESSIONS: 'preobrazovanie-bukvennyh-vyrazhenij',
    EQUATIONS: 'preobrazovanie-bukvennyh-vyrazhenij',
}
PRIMARY_TOPICS = {
    'integer_number_line': NUMBER_LINE, 'negative_numbers': NUMBER_LINE,
    'sign_rules_add_sub': ADDITION, 'sign_rules_mul_div': MULTIPLICATION,
    'distributive_property': EXPRESSIONS, 'expand_parentheses': EXPRESSIONS,
    'combine_like_terms': EXPRESSIONS, 'equation_balance': EQUATIONS,
    'linear_one_step': EQUATIONS, 'linear_parentheses': EQUATIONS,
}


class BankError(ValueError):
    pass


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode()).hexdigest()


def text_value(value, max_length):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= max_length and '\0' not in value


def code_value(value):
    return isinstance(value, str) and re.fullmatch('[a-z][a-z0-9_]{0,63}', value)


def validation_data(row):
    template = TEMPLATES[row['schema']]
    spec = template_validation_spec(template)
    checker_version = 1
    if "checker" in row:
        checker = row["checker"]
        fields = {"version", "equation_answer_mode"}
        if (not isinstance(checker, dict) or checker.keys() - {"initial_state"} != fields
                or type(checker["version"]) is not int or checker["version"] != 2):
            raise BankError("Invalid private checker declaration")
        checker_version = 2
        spec["equation_answer_mode"] = checker["equation_answer_mode"]
        if "initial_state" in checker:
            spec["initial_state"] = checker["initial_state"]
        try:
            split_equation_spec(template, spec)
        except CheckerSpecError as error:
            raise BankError(str(error)) from None
    if template.practice:
        spec['practice_hint'] = row['practice_hint']
    return {
        'checker_type': template.checker,
        'checker_version': checker_version,
        'answer_key': row['answer'],
        'accepted_variants': row['variants'],
        'validation_spec': spec,
        'canonical_solution': row['solution'],
    }


def validate_row(row):
    required = {'code', 'version', 'topic', 'schema', 'difficulty', 'statement', 'primary',
                'secondary', 'provenance', 'answer', 'variants', 'solution'}
    if (not isinstance(row, dict) or row.keys() - {"checker", "practice_hint"} != required or not code_value(row['code'])
            or type(row['version']) is not int or not 1 <= row['version'] < 2**31
            or not isinstance(row['topic'], str) or row['topic'] not in TOPICS
            or not isinstance(row['schema'], str) or row['schema'] not in TEMPLATES
            or type(row['difficulty']) is not int or row['difficulty'] not in DIFFICULTY_BANDS
            or not text_value(row['statement'], 2000) or not text_value(row['provenance'], 255)
            or not code_value(row['primary']) or not isinstance(row['secondary'], list)
            or not all(code_value(code) for code in row['secondary'])
            or len(set(row['secondary'])) != len(row['secondary']) or row['primary'] in row['secondary']
            or not isinstance(row['variants'], list) or not isinstance(row['solution'], list)
            or not row['solution'] or not all(text_value(step, 512) for step in row['solution'])):
        raise BankError('Invalid exercise fields or unknown input schema')
    if PRIMARY_TOPICS.get(row['primary']) != row['topic']:
        raise BankError('Primary skill belongs to a different pilot lesson')
    template = TEMPLATES[row['schema']]
    if template.practice_kind and (PRACTICE_V2_SCHEMAS.get(row['code']) != row['schema']
                                   or 'checker' in row):
        raise BankError('Practice v2 requires its assigned integer checker')
    if template.practice:
        if (PRACTICE_SCHEMAS.get(row['code']) != row['schema']
                or not text_value(row.get('practice_hint'), 512)):
            raise BankError('Practice version requires its reviewed hint and assigned schema')
        expected_mode = {'g6_balance_01': 'TRANSFORMED_EQUATION', 'g6_linear_paren_01': 'SOLUTION'}.get(row['code'])
        checker = row.get('checker')
        if (expected_mode is None and 'checker' in row) or (
                expected_mode is not None and (not isinstance(checker, dict)
                    or checker.get('equation_answer_mode') != expected_mode)):
            raise BankError('Practice version has the wrong exact checker mode')
    elif 'practice_hint' in row:
        raise BankError('Practice hint requires a practice version')
    for answer in (row['answer'], *row['variants']):
        if template.mode == 'STRUCTURED_SOLUTION':
            fields = {name for name, _ in template.fields}
            if not isinstance(answer, dict) or answer.keys() != fields or not all(
                    text_value(value, 512) for value in answer.values()):
                raise BankError('Structured answer does not match its fields')
        elif not text_value(answer, 512):
            raise BankError('Invalid answer format')
    if "checker" in row:
        spec = validation_data(row)["validation_spec"]
        spec.pop('practice_hint', None)
        try:
            validate_equation_references(template, spec, row["answer"], row["variants"])
        except CheckerSpecError as error:
            raise BankError(str(error)) from None


def summarize(rows):
    modes = Counter()
    primary = Counter()
    levels = defaultdict(set)
    structures = set()
    topics = Counter()
    for row in rows:
        mode = TEMPLATES[row['schema']].mode
        modes[mode] += 1
        topics[row['topic']] += 1
        if mode == 'SELF_CHECK':
            continue
        primary[row['primary']] += 1
        levels[row['primary']].add(row['difficulty'])
        if mode == 'STRUCTURED_SOLUTION':
            structures.add(row['schema'])
    return {'modes': dict(modes), 'assessed': sum(primary.values()), 'primary': dict(primary),
            'levels': {code: sorted(values) for code, values in levels.items()},
            'structured_schemas': sorted(structures), 'topics': dict(topics)}


def read_package(path, *, include_scope=False):
    max_bytes = 1024 * 1024
    with path.open('rb') as source:
        raw = source.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise BankError('Oversized bank package')
    data = decode_json(raw)
    required = {'bank_version', 'exercises'}
    if (not isinstance(data, dict) or not required <= data.keys() <= required | {'archive'}
            or data['bank_version'] not in {'pilot-v1', 'practice-v2-slice'} or not isinstance(data['exercises'], list)
            or not isinstance(data.get('archive', []), list)):
        raise BankError('Unknown or malformed pilot bank package')
    rows, archive = data['exercises'], data.get('archive', [])
    scoped = data['bank_version'] == 'practice-v2-slice'
    coverage = validate_practice_slice(rows, archive) if scoped else validate_rows(rows)
    retirement_targets(rows, archive)
    result = (rows, coverage, sha256(raw).hexdigest(), archive)
    return (*result, scoped) if include_scope else result


def validate_practice_slice(rows, archive):
    for row in rows:
        validate_row(row)
    if (len(rows) != len(PRACTICE_V2_SCHEMAS)
            or {row['code']: row['schema'] for row in rows} != PRACTICE_V2_SCHEMAS):
        raise BankError('Practice slice must contain exactly its two approved exercise identities')
    targets = retirement_targets(rows, archive)
    if targets != {row['code']: row['version'] - 1 for row in rows}:
        raise BankError('Practice slice must explicitly replace each exact previous version')
    return summarize(rows)


def retirement_targets(rows, archive):
    incoming = {row['code']: row['version'] for row in rows}
    targets = {}
    for item in archive:
        if (not isinstance(item, dict) or item.keys() != {'code', 'version'} or not code_value(item['code'])
                or type(item['version']) is not int or not 1 <= item['version'] < 2**31):
            raise BankError('Invalid archive target; specify the exercise code and exact version')
        code, number = item['code'], item['version']
        if code in targets or (code in incoming and incoming[code] <= number):
            raise BankError('An archive target must be unique and omitted or superseded by the reviewed bank')
        targets[code] = number
    return targets


def validate_rows(rows):
    for row in rows:
        validate_row(row)
    if len({row['code'] for row in rows}) != len(rows):
        raise BankError('Duplicate exercise identity in bank')
    summary = summarize(rows)
    modes, primary = summary['modes'], summary['primary']
    codes = sorted(primary)
    if (summary['assessed'] != 40 or modes.get('SELF_CHECK', 0) < 3 or modes.get('STEP_BY_STEP', 0) < 12
            or modes.get('FINAL_ANSWER', 0) < 12 or len(summary['structured_schemas']) < 2
            or any(count != 4 for count in primary.values())
            or any(len(levels) < 2 for levels in summary['levels'].values())
            or digest(codes) != PILOT_CODES_DIGEST or set(summary['topics']) != set(TOPICS)):
        raise BankError('Pilot bank does not meet the coverage quotas')
    if any(code not in primary for row in rows for code in (row['primary'], *row['secondary'])):
        raise BankError('Bank references an unknown pilot skill')
    return summary
