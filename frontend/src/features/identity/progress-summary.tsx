import {createContext, useCallback, useContext, useEffect, useState, type ReactNode} from 'react';
import {useLocation} from 'react-router';
import {createProgressClient, type AccountProgressSummary} from '../../shared/api/progress-client';
import {RequestScope} from '../../shared/api/request-scope';
import {useSession} from './session';

const api = createProgressClient();
const emptySummary = {summary: null, refresh: async () => {}};
const ProgressSummaryContext = createContext<{
  summary: AccountProgressSummary | null;
  refresh: () => Promise<void>;
}>(emptySummary);

export function ProgressSummaryProvider({children}: {children: ReactNode}) {
  const {user, status} = useSession();
  const locationKey = useLocation().key;
  const owner = user && status === 'ready' ? String(user.id) : null;
  const [scope] = useState(() => new RequestScope());
  const [snapshot, setSnapshot] = useState<AccountProgressSummary | null>(null);

  // Hide and discard a prior owner's snapshot in the render that sees the new session.
  const summary = snapshot?.user_id === owner ? snapshot : null;
  if (snapshot && !summary) setSnapshot(null);

  const refresh = useCallback(async () => {
    if (owner === null) return;
    const request = scope.begin();
    const result = await api.call('get_account_progress_summary', {signal: request.signal});
    if (!request.isCurrent()) return;

    const value = result.ok ? result.value.data : null;
    setSnapshot(value && value.user_id === owner && value.active_skill_count > 0 && value.average_mastery !== null
      && value.mastered_skill_count <= value.active_skill_count ? value : null);
  }, [owner, scope]);

  useEffect(() => {
    void refresh();
    return () => scope.dispose();
  }, [refresh, scope, locationKey, user]);

  return <ProgressSummaryContext.Provider value={{summary, refresh}}>
    {children}
  </ProgressSummaryContext.Provider>;
}

export function useProgressSummary() {
  return useContext(ProgressSummaryContext);
}
