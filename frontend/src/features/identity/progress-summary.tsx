import {createContext, useCallback, useContext, useEffect, useState, type ReactNode} from 'react';
import {useLocation} from 'react-router';
import type {AccountProgressSummary} from '../../shared/api/progress-client';
import {RequestScope} from '../../shared/api/request-scope';
import {useSession} from './session';

const emptySummary = {summary: null, failed:false, refresh: async () => {}};
const ProgressSummaryContext = createContext<{
  failed:boolean;
  summary: AccountProgressSummary | null;
  refresh: () => Promise<void>;
}>(emptySummary);

export function ProgressSummaryProvider({children}: {children: ReactNode}) {
  const {user, status} = useSession();
  const {pathname,search} = useLocation();
  const trend = /^\/account\/?$/.test(pathname) && new URLSearchParams(search).get('section') === 'progress';
  const owner = user && status === 'ready' ? String(user.id) : null;
  const grade = user?.selected_grade_id == null ? null : String(user.selected_grade_id);
  const [failed,setFailed] = useState(false);
  const [scope] = useState(() => new RequestScope());
  const [snapshot, setSnapshot] = useState<AccountProgressSummary | null>(null);

  // Hide and discard a prior owner's snapshot in the render that sees the new session.
  const summary = snapshot?.user_id === owner && snapshot.grade_id === grade ? snapshot : null;
  if (snapshot && !summary) setSnapshot(null);

  const refresh = useCallback(async () => {
    if (owner === null) return;
    setFailed(false);
    const request = scope.begin();
    // Guests never need the generated Progress schemas.
    const client = await import('../../shared/api/progress-client').catch(() => null);
    if (!request.isCurrent()) return;
    if (!client) {
      setFailed(true);
      return;
    }
    const result = await client.createProgressClient().call('get_account_progress_summary', {
      signal: request.signal, trend,
    });
    if (!request.isCurrent()) return;

    const value = result.ok ? result.value.data : null;
    const valid = value?.user_id === owner && value.grade_id === grade;
    setFailed(!valid);
    setSnapshot(valid ? value : null);
  }, [owner, grade, scope, trend]);

  useEffect(() => {
    // Ignore a discarded mount before starting a network request.
    let active = true;
    queueMicrotask(() => { if (active) void refresh(); });
    return () => { active = false; scope.dispose(); };
  }, [refresh, scope]);

  return <ProgressSummaryContext.Provider value={{summary, failed, refresh}}>
    {children}
  </ProgressSummaryContext.Provider>;
}

export function useProgressSummary() {
  return useContext(ProgressSummaryContext);
}
