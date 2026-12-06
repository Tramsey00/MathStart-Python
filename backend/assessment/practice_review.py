"""Local, snapshot-bound practice feedback."""
import re
from dataclasses import dataclass

from backend.infrastructure.http import transport as wire


def document_text(document):
    return '\n'.join(' '.join(run['text'] if run['type'] == 'text' else run['latex']
                             for run in paragraph['runs']) for paragraph in document['paragraphs'])


def has_solution(document):
    return any(run['text'].strip() if run['type'] == 'text'
               else re.search(r'\w', re.sub(r'\\[a-zA-Z]+', '', run['latex']))
               for paragraph in document['paragraphs'] for run in paragraph['runs'])


def simulate_review(document, rubric):
    if rubric != 'linear-parentheses-v1':
        raise wire.unavailable()
    text = re.sub(r'\\left|\\right', '', document_text(document).lower()).replace('−', '-')
    divided = re.search(r'(?<!\w)x\s*-\s*2\s*=\s*4(?![\w.,])', text)
    expanded = (re.search(r'(?<!\w)3\s*x\s*-\s*6\s*=\s*12(?![\w.,])', text)
                and re.search(r'(?<!\w)3\s*x\s*=\s*18(?![\w.,])', text))
    if divided or expanded:
        return {'outcome': 'CORRECT', 'message': 'Ход решения верный.'}
    if '=' in text and len(text) >= 8:
        return {'outcome': 'POSSIBLE_ISSUE', 'message': 'Проверь преобразования. Запиши, что получилось после первого действия.'}
    return {'outcome': 'INSUFFICIENT', 'message': 'Добавь хотя бы одно преобразование уравнения.'}


def diagnose_solution(document):
    text = re.sub(r'\\left|\\right', '', document_text(document)).replace('−', '-')
    divided = re.search(r'^\s*x[ \t]*-[ \t]*2[ \t]*=[ \t]*(-?\d{1,8})[ \t]*$', text, re.I | re.M)
    expanded = re.search(r'(?<!\w)3\s*x\s*-\s*(\d{1,8})\s*=', text, re.I)
    if divided and int(divided[1]) != 4:
        return {'outcome': 'POSSIBLE_ISSUE',
                'message': 'Проверь правую часть в строке после деления на 3.'}
    if expanded and int(expanded[1]) != 6:
        return {'outcome': 'POSSIBLE_ISSUE',
                'message': 'Проверь строку с раскрытием скобок: умножь на 3 оба слагаемых.'}
    result = simulate_review(document, 'linear-parentheses-v1')
    if result['outcome'] == 'CORRECT':
        return {'outcome': 'CORRECT',
                'message': 'В распознанном ходе явной ошибки нет. Сверь последнее действие и число в ответе.'}
    return {'outcome': 'INSUFFICIENT',
            'message': 'Место ошибки пока не видно. Добавь строку с первым преобразованием.'}


@dataclass(frozen=True)
class ReviewInput:
    statement: str
    correct_answer: str
    document: dict


def substantive_document(document):
    return bool(document and any(
        re.search(r'[^\W_]', run['text'] if run['type'] == 'text'
                  else re.sub(r'\\[a-zA-Z]+', '', run['latex']))
        for paragraph in document['paragraphs'] for run in paragraph['runs']
    ))


def evaluate_retry_review(request: ReviewInput):
    if not substantive_document(request.document):
        raise wire.invalid()
    return {
        'outcome': 'INSUFFICIENT',
        'message': 'Запись получена. В пилоте реальный разбор пока недоступен.',
    }
