"""Small, bounded grammars for the exact forms in the grades 5–10 edition."""
from fractions import Fraction
from math import gcd
import re

FORMS = ('FRACTION', 'REDUCED', 'PAIR', 'ROOTS', 'RADICAL', 'INTERVAL', 'UNION')
INT = r'[+-]?[0-9]{1,32}'


def interval(value):
    match = re.fullmatch(rf'([(\[])({INT});({INT}|\+?∞)([)\]])', value)
    if not match:
        raise ValueError
    left, start, end, right = match.groups()
    if end.endswith('∞'):
        if right != ')':
            raise ValueError
        return left, int(start), '∞', right
    if int(start) >= int(end):
        raise ValueError
    return left, int(start), int(end), right


def normalize(form, raw):
    """Raise before recording an attempt for incomplete or unsupported notation."""
    if not isinstance(raw, str) or not 1 <= len(raw) <= 512:
        raise ValueError
    value = raw.strip().replace('−', '-')
    if form == 'INTEGER':
        if not re.fullmatch(r'[+-]?[ \t]*[0-9]+', value):
            raise ValueError
        return int(''.join(value.split()))
    value = re.sub(r'\s*([;/∪U·*])\s*', r'\1', value)
    value = re.sub(r'^([(\[])\s+|\s+([)\]])$', r'\1\2', value)
    if form in ('FRACTION', 'REDUCED') and re.fullmatch(rf'{INT}/[0-9]{{1,32}}', value):
        n, d = map(int, value.split('/'))
        if not d or (form == 'REDUCED' and gcd(n, d) != 1):
            raise ValueError
        return Fraction(n, d)
    if form == 'PAIR':
        if value.startswith('(') and value.endswith(')'):
            value = value[1:-1]
        if re.fullmatch(rf'{INT};{INT}', value):
            return tuple(map(int, value.split(';')))
    if form == 'ROOTS':
        parts = value.split(';')
        if len(parts) == 2 and all(re.fullmatch(rf'{INT}(?:[.,][0-9]{{1,32}}|/[0-9]{{1,32}})?', x)
                                   for x in parts):
            try:
                roots = frozenset(Fraction(x.replace(',', '.')) for x in parts)
            except ZeroDivisionError:
                raise ValueError from None
            if len(roots) == 2:
                return roots
    if form == 'RADICAL':
        match = re.fullmatch(rf'({INT})(?:·?√([0-9]{{1,32}})|\*sqrt\(([0-9]{{1,32}})\))', value)
        if match:
            return int(match[1]), int(match[2] or match[3])
    if form == 'INTERVAL':
        return interval(value)
    if form == 'UNION':
        parts = re.split('[∪U]', value)
        if len(parts) == 2:
            return frozenset(map(interval, parts))
    raise ValueError
