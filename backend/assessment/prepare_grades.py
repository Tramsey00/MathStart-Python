"""Compile private author material into offline packages without DB access."""
import base64
import json
from pathlib import Path
import re

from backend.knowledge.vocabulary import LABELS
from .package import BankError

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'specs/exercises/proposed-bank-grades-5-10.md'
OUTPUT = ROOT / 'var/private/practice-5-10'
FORMS = {'Дробь': 'fraction', 'Несократимая дробь': 'reduced', 'Пара': 'pair',
         'Корни': 'roots', 'Промежуток': 'interval', 'Объединение': 'union', 'Радикал': 'radical'}
MODES = {'Только ответ': 'answer', 'Ответ и решение': 'solution'}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def catalogue():
    materials = ROOT / 'site_content'
    routes = read(materials / 'material-routes.json')['assignments']
    subjects = read(materials / 'material-subjects.json')['codes']
    files = re.findall(r'\]\(([^)]+/content.json)\)', (ROOT / 'curriculum/INDEX.md').read_text(encoding='utf-8'))
    lessons = {}
    for filename in files:
        doc = read(ROOT / 'curriculum' / filename)
        lessons[doc['slug']] = doc
    result = {}
    for route in routes:
        lesson = lessons[route['slug']]
        if (lesson['grade'] != f"{route['grade']}-klass" or subjects[lesson['subject']] != route['subject']
                or any(s['id'] == 'lesson-practice' for s in lesson['sections'])):
            raise BankError('Unexpected lesson identity or conflicting anchor')
        url = f"/materials/{route['grade']}-{route['subject']}-{route['number']}"
        result[url] = lesson
    return result


def figure(block, code, kind):
    match = re.search(r'!\[([^\]]+)\]\(figures/proposed-bank/' + code + '-' + kind + r'\.svg\)', block)
    if not match:
        raise BankError('Missing reviewed figure')
    svg = (SOURCE.parent / 'figures/proposed-bank' / f'{code}-{kind}.svg').read_text(encoding='utf-8').encode('utf-8')
    return {'alt': match[1], 'svg': base64.b64encode(svg).decode('ascii')}


def compile_rows():
    text = SOURCE.read_text(encoding='utf-8')
    index, cards = text.split('## 3. Карточки\n')
    cards = cards.split('## 4. Итоговая проверка покрытия')[0]
    lessons = catalogue()
    # Reviewed amendments to the private editorial map. Never reuse these IDs for the draft slice.
    revisions = {
        'b5b3': ('distributive_property', 'arithmetic_laws'),
        'b5d2': ('combine_like_terms', 'expression_value'),
        'b6g1': ('linear_one_step', 'sign_rules_mul_div'),
        'b6g2': ('linear_parentheses', 'expand_parentheses'),
        'b6g3': ('linear_one_step', 'sign_rules_add_sub'),
    }
    links = {}
    for line in index.splitlines():
        if '](/materials/' not in line:
            continue
        _, tag, topic, tasks, *extra = [part.strip() for part in line.split('|')]
        url = re.search(r'\]\((/materials/[^)]+)\)', topic)[1]
        for code, skill in re.findall(r'\[(\w+)\]\(#\1\) → `(\w+)`', tasks):
            if code in links:
                raise BankError('Duplicate ID in topic map')
            links[code] = tag, url, skill, re.findall(r'`(\w+)`', extra[0])
    rows = []
    tag = None
    for block in re.split(r'(?=^#{3,4} )', cards, flags=re.M):
        if group := re.match(r'### (\d+[A-G]) ·', block):
            tag = group[1]
        header = re.match(r'#### (b\w+) · (.+?) · `(\w+)`', block)
        if not header:
            continue
        code, mode, primary = header.groups()
        expected, url, skill, secondary = links.pop(code)
        doc = lessons[url]
        if (primary != skill or not code.startswith('b' + url.split('/')[2].split('-')[0])
                or (f'· {expected} ·' not in block if 'Дополнительные навыки' in block else tag != expected)):
            raise BankError(f'Card differs from map: {code}')
        intro, check = block.split('##### Авторская проверка')
        statement = intro.split('##### Ученику')[1].strip().split('\n\n')[0]
        answer = re.search(r'^\*\*Ответ\*\* — (.+?)\.(?: Принимается.*)?$', check, re.M)[1]
        raw_solution = check.split('**Решение.**')[1].split('<a id=')[0].strip()
        steps = [re.sub(r'^\d+\. (?:`\w+` · )?', '', line)
                 for line in raw_solution.splitlines() if line and not line.startswith(('   ', '**Вопрос'))]
        note = re.search(r'Вопрос реализации · ([^.]+)\.', check)
        suffix = '-' + FORMS[note[1]] if note else ''
        if code in revisions:
            primary, prior = revisions[code]
            if prior != skill:
                raise BankError('Unexpected skill revision')
            secondary = [prior]
        row = dict(code=code, version=1, topic=doc['slug'], primary=primary, secondary=secondary,
                   schema=f'practice-retry-{MODES[mode]}{suffix}-v1',
                   difficulty=4 if code.endswith(("geo4", "stat4")) else 2 if mode == 'Только ответ' else 3,
                   provenance='grades-5-10-v1/' + code, statement=statement, answer=answer,
                   variants=[], solution=steps, card={'title': LABELS[primary][0]},
                   catalogue={k: doc[k] for k in ('grade', 'subject', 'section')} | {'url': url})
        if 'geo4' in code:
            row['card']['figure'] = figure(intro, code, 'statement')
            row['solution_figure'] = figure(check, code, 'solution')
        rows.append(row)
    if links or len(rows) != 150:
        raise BankError('Missing cards')
    return rows


def main():
    rows = compile_rows()
    index = ROOT / 'frontend/src/features/lesson-practice/bank-topics.json'
    if sorted({row['topic'] for row in rows}) != read(index):
        raise BankError('Frontend discovery list differs from the editorial topic map')
    OUTPUT.mkdir(parents=True, exist_ok=True)
    archive = read(ROOT / 'specs/exercises/grades-5-10-archive.json')
    payload = {'bank_version': 'grades-5-10-v1', 'exercises': rows, 'archive': archive,
               'knowledge': LABELS}
    (OUTPUT / 'full-skills.json').write_bytes(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                                        indent=2).encode('utf-8'))
    print(len(rows), len({r['topic'] for r in rows}), len(LABELS))


if __name__ == '__main__':
    main()
