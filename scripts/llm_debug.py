"""Windows host-dev only. One volatile record, no network listener or debug files."""
import argparse
import hashlib
import json
import mmap
from pathlib import Path
import re
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
SIZE = 128 * 1024
TTL = 1800
ORIGIN = 'http://127.0.0.1:8131'
STAGES = ('json', 'schema', 'taxonomy', 'markup', 'fragment', 'disclosure', 'math')


def tag():
    manifest = json.loads((ROOT / 'var/local/dev/processes.json').read_text(encoding='utf8'))
    if manifest.get('owner') != str(ROOT) or manifest.get('origin') != ORIGIN:
        raise ValueError
    return 'Local\\MathStartFeedback-' + hashlib.sha256(manifest['instance'].encode()).hexdigest()


def install_host(values):
    from backend.assessment import practice_ai
    from scripts.team_local import installation, local_database_url
    try:
        if (values.get('MATHSTART_PUBLIC_ORIGIN') == ORIGIN and
                values.get('MATHSTART_DATABASE_URL') == local_database_url(installation(), 'runtime')):
            practice_ai.local_debug = LastFeedback(tag())
    except Exception:
        return  # Standalone preview or missing manifest. Stay disabled.


def diagnostic(settings, trace, fields):
    meta = fields['versions']
    stages = trace.get('stages', {})
    checks = {name: stages.get(name, 'not_run') for name in STAGES}
    reason = meta.get('rejection_reason')
    if 'stages' in trace and reason != 'unrecognized' and reason:
        pending = next((name for name in STAGES if name not in stages), None)
        if pending:
            checks[pending] = reason
    content = trace.get('content')
    # Never retain provider internals, credentials or contact-like strings, even in malformed content.
    blocked = not isinstance(content, str) or len(content) > 8192
    proposal = None
    if not blocked:
        try:
            proposal = json.loads(content)
        except (ValueError, RecursionError):
            pass
        for value in (content, json.dumps(proposal, ensure_ascii=False)):
            if (settings.api_key in value or re.search(
                    r'authorization|bearer|cookie|api[_-]?key|sessionid|<\s*/?\s*think|reasoning|'
                    r'["\x27](?:analysis|thinking|chain_of_thought|messages)["\x27]\s*:|'
                    r'reference_solution|system_prompt|@|(?:\d[ ().-]*){9}|[\w-]{48,}', value, re.I)):
                blocked = True
    if blocked:
        content = proposal = None
    return dict(timestamp=int(time.time()), model=fields.get('reported_model', settings.model),
                prompt=meta['prompt'], finish_reason=meta.get('finish_reason'), status=fields['status'],
                rejection_reason=reason, checks=checks, raw_content=content, withheld=blocked,
                proposed={k: proposal.get(k) for k in ('error_type', 'error_step', 'explanation')}
                if isinstance(proposal, dict) else None,
                student_result=None if blocked and fields.get('review') else fields.get('review') or 'Неверно',
                tokens=dict(input=fields.get('input_tokens'), completion=fields.get('output_tokens'),
                            reasoning=fields.get('reasoning_tokens'), final=meta.get('final_tokens'),
                            cached=fields.get('cached_tokens')),
                latency_ms=fields['duration_ms'],
                cost_rub=None if fields.get('cost_units') is None else fields['cost_units'] / 10_000_000)


class LastFeedback:
    def __init__(self, name):
        self.slot = mmap.mmap(-1, SIZE, tagname=name)
        self.lock = threading.Lock()
        self.timer = None
        self.slot[:] = bytes(SIZE)
        self.slot[-1] = 1  # Readiness marker, independent of any captured result.

    def expire(self):
        with self.lock:
            if self.timer is threading.current_thread():
                self.slot[:-1] = bytes(SIZE - 1)

    def __call__(self, settings, trace, fields):
        data = json.dumps(diagnostic(settings, trace, fields), ensure_ascii=False).encode()
        with self.lock:
            if self.timer:
                self.timer.cancel()
            self.slot[:-1] = bytes(SIZE - 1)
            if len(data) < SIZE:
                self.slot[:len(data)] = data
                self.timer = threading.Timer(TTL, self.expire)
                self.timer.daemon = True
                self.timer.start()


def main(*, status=False):
    if sys.platform != 'win32':
        return 'Требуется Windows host-dev.'
    try:
        with mmap.mmap(-1, SIZE, tagname=tag(), access=mmap.ACCESS_READ) as slot:
            if status:
                if slot[-1] != 1:
                    return 'Host-dev viewer unavailable'
                print('Host-dev viewer ready')
                return
            record = json.loads(slot[:-1].rstrip(b'\0'))
        if not 0 <= time.time() - record['timestamp'] < TTL:
            raise ValueError
    except (OSError, KeyError, ValueError):
        return 'Нет свежего тестового ответа в текущем host-dev.'
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--status', action='store_true', help='Check the local viewer without reading a reply')
    sys.exit(main(status=parser.parse_args().status))
