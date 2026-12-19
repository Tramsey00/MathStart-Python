"""Single non-streaming request. Never log exceptions, headers or message bodies."""
import asyncio
from dataclasses import dataclass, field
import json
from pathlib import Path

import httpx

PRIVATE = Path(__file__).resolve().parents[2] / 'var/local/team/selectel.json'
MAX_OUTPUT = 2560
PROVIDER_TIMEOUT = 20


@dataclass(frozen=True)
class Settings:
    api_key: str = field(default='', repr=False)
    enabled: bool = False
    debug_llm: bool = False
    debug_username: str = ''
    debug_user_ids: list[int] = field(default_factory=list, repr=False)
    budget_rub: int = 0
    requests_per_minute: int = 3
    input_limit: int = 16384
    output_limit: int = MAX_OUTPUT
    reasoning_mode: str = 'direct'
    temperature: float = 1.0
    top_p: float = 0.95
    model: str = 'qwen4-35b-a3b'
    base_url: str = 'https://api.tf.selcloud.ru/v1'

    def ready(self):
        return (self.enabled is True and isinstance(self.api_key, str) and bool(self.api_key.strip())
                and self.reasoning_mode in ('direct', 'standard')
                and type(self.temperature) in (float, int) and 0 <= self.temperature <= 2
                and type(self.top_p) in (float, int) and 0 < self.top_p <= 1
                and type(self.output_limit) is int and 1 <= self.output_limit <= MAX_OUTPUT
                and self.base_url == 'https://api.tf.selcloud.ru/v1'
                and isinstance(self.model, str) and 0 < len(self.model) <= 128
                and all(type(n) is int and 0 < n <= 1_000_000 for n in (
                    self.budget_rub, self.requests_per_minute, self.input_limit, self.output_limit)))

    @classmethod
    def load(cls):
        return cls(**json.loads(PRIVATE.read_text(encoding='utf-8-sig'))) if PRIVATE.exists() else cls()


# 10^-7 RUB per unit, cabinet tariff. Reasoning is part of completion.
TARIFF = 'selectel-2026-12-v1'


def upper_cost(prompt, output):
    return 204 * prompt + 816 * output


def usage(raw):
    prompt, output = raw['prompt_tokens'], raw['completion_tokens']
    cached = (raw.get('prompt_tokens_details') or {}).get('cached_tokens')
    reasoning = (raw.get('completion_tokens_details') or {}).get('reasoning_tokens')
    if any(type(n) is not int or not 0 <= n <= 10_000_000 for n in (prompt, output,
            0 if cached is None else cached, 0 if reasoning is None else reasoning)):
        raise ValueError
    if (cached or 0) > prompt or (reasoning or 0) > output or raw.get('total_tokens', prompt + output) != prompt + output:
        raise ValueError
    upper = upper_cost(prompt, output)
    return dict(input_tokens=prompt, output_tokens=output, cached_tokens=cached, reasoning_tokens=reasoning,
                cost_units=None if cached is None else upper - 153 * cached, reserved_units=upper - 153 * (cached or 0))


async def complete(settings, messages, *, transport=None):
    if not settings.ready():
        raise ValueError
    async with asyncio.timeout(PROVIDER_TIMEOUT):
        async with httpx.AsyncClient(transport=transport or httpx.AsyncHTTPTransport(retries=0, trust_env=False),
                                     timeout=PROVIDER_TIMEOUT, trust_env=False, follow_redirects=False) as client:
            async with client.stream('POST', settings.base_url + '/chat/completions',
                    headers={'Authorization': 'Bearer ' + settings.api_key},
                    json={'model': settings.model, 'messages': messages,
                          'temperature': settings.temperature, 'top_p': settings.top_p,
                          'max_tokens': settings.output_limit, 'stream': False}) as response:
                response.raise_for_status()
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > 131072:
                        raise ValueError
                return json.loads(data)
