import {useId, useRef, useState} from 'react';
import UserResponse from '../../shared/api/generated/UserResponse.mjs';
import {parseJson} from '../../shared/api/json-boundary';
import {api, useSession, type User} from './session';

const storageKey = 'mathstart.host-dev-profile-reset';
type PendingReset = {key: string; source: string};

function restorePending(): PendingReset | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey) ?? 'null') as PendingReset | null;
    return saved && /^[0-9a-f-]{36}$/.test(saved.key) && /^[1-9][0-9]*$/.test(saved.source) ? saved : null;
  } catch {
    return null;
  }
}

function rememberPending(value: PendingReset | null) {
  try {
    if (value) sessionStorage.setItem(storageKey, JSON.stringify(value));
    else sessionStorage.removeItem(storageKey);
  } catch {
    // The ref still preserves retries in this view when storage is disabled.
  }
}

async function switchProfile(key: string): Promise<User | null> {
  const csrf = await api.call('get_csrf', {timeoutMs: 8_000});
  if (!csrf.ok) return null;
  try {
    const response = await fetch('/api/_host-dev/profile-reset/', {
      method: 'POST', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
      signal: AbortSignal.timeout(10_000), body: '{}',
      headers: {Accept: 'application/json', 'Content-Type': 'application/json',
        'X-CSRFToken': csrf.value.data.csrf_token, 'Idempotency-Key': key},
    });
    if (response.status !== 200 || !/^application\/json(?:;|$)/i.test(response.headers.get('Content-Type') ?? '')) {
      return null;
    }
    const value = parseJson(await response.text());
    return UserResponse(value) ? (value as {data: User}).data : null;
  } catch {
    return null;
  }
}

export function HostDevProfileReset({disabled, onBusy}: {disabled: boolean; onBusy: (busy: boolean) => void}) {
  const {user, status, refresh, sessionChanged} = useSession();
  const hint = useId();
  const [pending, setPending] = useState(restorePending);
  const [message, setMessage] = useState('');
  const running = useRef(false);

  async function reset() {
    if (disabled || running.current || !user) return;
    running.current = true;
    onBusy(true);
    setMessage('Переключаем профиль…');
    const request = pending ?? {key: crypto.randomUUID(), source: String(user.id)};
    setPending(request);
    rememberPending(request);

    try {
      const expected = await switchProfile(request.key);
      sessionChanged();
      const current = await refresh();
      if (current && String(current.id) !== request.source && (!expected || expected.id === current.id)) {
        // The destination now owns the browser cookie and can retire the source session.
        const confirmed = await switchProfile(request.key);
        if (confirmed?.id === current.id) {
          setPending(null);
          rememberPending(null);
          setMessage('Чистый профиль открыт.');
          return;
        }
        await refresh();
      }
      setMessage('Не удалось подтвердить переключение. Сессия перечитана. Повторите тот же запрос.');
    } finally {
      running.current = false;
      onBusy(false);
    }
  }

  if ((!user || status !== 'ready') && !message) return null;
  return <section className="account-pane" aria-label="Локальная разработка" aria-busy={running.current}>
    {status === 'ready' && user && <>
      <button className="identity-secondary" type="button" disabled={disabled}
        aria-describedby={hint} onClick={() => void reset()}>
        {pending && !running.current ? 'Повторить переключение (dev)' : 'Начать заново (dev)'}
      </button>
      <p className="identity-hint" id={hint}>Откроется чистый профиль для проверки. Выбранный класс и данные прежнего профиля сохранятся.</p>
    </>}
    {message && <p className="account-feedback" role="status">{message}</p>}
  </section>;
}
