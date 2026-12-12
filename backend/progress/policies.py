"""Explicit immutable policy mapping, also available in the API-only image."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from ._r03_v1 import ContractError


@lru_cache(maxsize=1)
def verify_policies():
    root = Path(__file__).resolve().parents[2]
    policy = json.loads((root/'specs/progress/policy-versions-v1.json').read_text(encoding='utf-8'))
    if (policy['numeric_policy'], policy['completion_policy'], policy['projection_policy']) != ('progress-v1','progress-v1.1','progress-v1.1'):
        raise ContractError('Unregistered Progress policy')
    sources = {path: policy['sources'][path] for path in (
        'backend/progress/_r03_v1.py', 'backend/progress/_r03a_v1.py'
    )}
    # The grades variant changes only the three skill membership checks in R03A.
    sources.update({
        'backend/progress/completion_grades.py':
            '4e4822431db4f5e751c5f61118ae36cf54e65fd775c7b02ed37c45ebe864e7a5',
        'backend/knowledge/vocabulary.py':
            '46b7b63946db0112f1eb45ac2bc33e893701812534f506e4e2fef7fc284c750f',
    })
    for path, expected in sources.items():
        if sha256((root/path).read_bytes().replace(b'\r\n',b'\n')).hexdigest() != expected:
            raise ContractError('Progress policy source changed without version/review')
