const transient = new Set([408, 429, 502, 503, 504]);

function retryDelay(response: Response) {
  if (!transient.has(response.status)) return null;
  const header = response.headers.get('Retry-After');
  if (header === null) return response.status === 429 ? null : 300;
  const delay = /^\d+$/.test(header) ? Number(header) * 1000 : Date.parse(header) - Date.now();
  // Surface long waits to the caller. Never shorten a server-requested delay.
  return Number.isFinite(delay) && delay <= 3000 ? Math.max(300, delay) : null;
}

function wait(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    signal.throwIfAborted();
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', cancel);
      resolve();
    }, ms);
    function cancel() {
      clearTimeout(timer);
      reject(signal.reason);
    }
    signal.addEventListener('abort', cancel, {once: true});
  });
}

// One budget covers both attempts, backoff and response body consumption.
export async function safeRead(input: string, init: RequestInit, fetcher: typeof fetch = fetch): Promise<Response> {
  if ((init.method ?? 'GET') !== 'GET' || input.split('?')[0] === '/api/v1/auth/csrf/') {
    return fetcher(input, init);
  }
  // A cold publication integrity check took 23s. Keep shorter caller limits in force.
  const readsPublication = /^\/api\/v1\/(progress|adaptive|topics|notes|practice)\//.test(input);
  const deadline = AbortSignal.timeout(readsPublication ? 30_000 : 15_000);
  const signal = init.signal ? AbortSignal.any([init.signal, deadline]) : deadline;
  const options = {...init, signal};
  // Give an immediately disposed React effect a chance to cancel before dispatch.
  await Promise.resolve();
  signal.throwIfAborted();
  let first: Response | undefined;
  try {
    first = await fetcher(input, options);
  } catch (error) {
    if (!(error instanceof TypeError) || signal.aborted) throw error;
  }
  signal.throwIfAborted();
  let delay = 300;
  if (first) {
    const retry = retryDelay(first);
    if (retry === null) return first;
    void first.body?.cancel().catch(() => {});
    delay = retry;
  }
  await wait(delay, signal);
  signal.throwIfAborted();
  return fetcher(input, options);
}
