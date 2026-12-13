import {useCallback, useEffect, useRef, useState} from 'react';
import {Link} from 'react-router';
import {createProgressClient, type AccountSkillProgress, type AccountTopicProgress,
  type ProgressResult, type SkillProgress} from '../../shared/api/progress-client';
import {RequestScope} from '../../shared/api/request-scope';
import {useProgressSummary} from './progress-summary';
import {skillLabel} from './skill-labels';

const api = createProgressClient();
const percent = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2});
const skillStatus: Record<SkillProgress['status'], string> = {
  NOT_STARTED: 'Не начат',
  LEARNING: 'В процессе',
  WEAK: 'Требует повторения',
  MASTERED: 'Освоен',
};

type Page<T> = {data: T[]; meta: {pagination: {next_cursor: string | null}}};
type PageReader<T> = (cursor: string | null, signal: AbortSignal) => Promise<ProgressResult<Page<T>>>;

function useProgressPage<T>(read: PageReader<T>) {
  const [scope] = useState(() => new RequestScope());
  const [items, setItems] = useState<T[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  const load = useCallback(async (cursor: string | null) => {
    const request = scope.begin();
    setLoading(true);
    setError(false);
    if (!cursor) {
      setItems([]);
      setNext(null);
    }
    const response = await read(cursor, request.signal);
    if (!request.isCurrent()) return;
    if (response.ok) {
      setItems(items => cursor ? [...items, ...response.value.data] : response.value.data);
      setNext(response.value.meta.pagination.next_cursor);
    } else {
      if (response.status === 401) {
        setItems([]);
        setNext(null);
      }
      setError(true);
    }
    setLoading(false);
  }, [read, scope]);

  useEffect(() => {
    void load(null);
    return () => scope.dispose();
  }, [load, scope]);
  return {items, next, loading, error, load};
}

function PageStatus<T>({page, empty}: {page: ReturnType<typeof useProgressPage<T>>; empty: string}) {
  return <>
    {page.loading && <p role="status">Загружаем прогресс…</p>}
    {page.error && <p role="status">Не удалось загрузить прогресс.</p>}
    {!page.loading && !page.error && page.items.length === 0 && <p>{empty}</p>}
    {(page.error || page.next) && <button className="identity-secondary" type="button" disabled={page.loading}
      onClick={() => void page.load(page.next)}>{page.error ? 'Повторить' : 'Показать ещё'}</button>}
  </>;
}

function ProgressNumbers({mastery, confidence}: {mastery: number; confidence: number}) {
  return <dl className="account-progress-numbers">
    <div><dt>Владение</dt><dd>{percent.format(mastery)} / 100</dd></div>
    <div><dt>Уверенность оценки</dt><dd>{percent.format(confidence)} / 100</dd></div>
  </dl>;
}

const readSkills: PageReader<AccountSkillProgress> = (cursor, signal) =>
  api.call('list_account_progress_skills', {signal, query: {page_size: 20, ...(cursor ? {cursor} : {})}});

function SkillProgressList({refreshTopics}: {refreshTopics: () => void}) {
  const page = useProgressPage(readSkills);
  const {refresh: refreshSummary} = useProgressSummary();
  const [message, setMessage] = useState('');
  const [pending, setPending] = useState<string | null>(null);
  const [mutationScope] = useState(() => new RequestScope());
  const receiptKeys = useRef(new Map<string, string>());
  useEffect(() => () => mutationScope.dispose(), [mutationScope]);

  async function report(code: string) {
    const request = mutationScope.begin();
    const key = receiptKeys.current.get(code) ?? crypto.randomUUID();
    receiptKeys.current.set(code, key);
    setPending(code);
    setMessage('');
    const result = await api.call('create_self_report', {
      signal: request.signal, idempotencyKey: key, body: {skill_codes: [code]},
    });
    if (!request.isCurrent()) return;
    if (result.ok || result.outcome !== 'unknown') receiptKeys.current.delete(code);
    if (result.ok || result.code === 'STATE_CONFLICT') {
      setMessage(result.ok ? 'Самооценка сохранена.' : 'У навыка уже есть оценённая работа. Самооценка недоступна.');
      refreshTopics();
      void refreshSummary();
      await page.load(null);
    } else {
      setMessage('Не удалось подтвердить самооценку. Попробуйте ещё раз.');
    }
    if (request.isCurrent()) setPending(null);
  }

  return <section className="account-pane" aria-labelledby="account-skills" aria-busy={page.loading}>
    <h3 id="account-skills">Навыки</h3>
    {message && <p role="status">{message}</p>}
    {page.items.length > 0 && <ul className="account-progress-list">
      {page.items.map(({name, has_assessed_evidence, self_report_available, progress}) => {
        const label = skillLabel(progress.skill_code, name);
        return <li key={progress.skill_code}>
          <h4>{label}</h4>
          <p>{skillStatus[progress.status]}</p>
          <ProgressNumbers mastery={progress.mastery} confidence={progress.confidence}/>
          {!has_assessed_evidence && <p className="identity-hint">Оценённых подтверждений пока нет.</p>}
          {progress.self_reported && <p className="identity-hint">Отмечен вами как знакомый.</p>}
          {self_report_available && <button className="identity-secondary" type="button"
            disabled={pending !== null} aria-label={`Отметить знакомым: ${label}`}
            onClick={() => void report(progress.skill_code)}>
            {pending === progress.skill_code ? 'Сохраняем…' : 'Отметить знакомым'}
          </button>}
        </li>;
      })}
    </ul>}
    <PageStatus page={page} empty="Навыки пока не опубликованы."/>
  </section>;
}

function TopicProgressList({gradeId}: {gradeId: string | number | null}) {
  const read = useCallback<PageReader<AccountTopicProgress>>((cursor, signal) =>
    api.call('list_account_progress_topics', {signal, query: {
      page_size: 15, ...(gradeId === null ? {} : {grade_id: gradeId}), ...(cursor ? {cursor} : {}),
    }}), [gradeId]);
  const page = useProgressPage(read);
  return <section className="account-pane" aria-labelledby="account-topics" aria-busy={page.loading}>
    <h3 id="account-topics">{gradeId === null ? 'Темы' : 'Темы моего класса'}</h3>
    {page.items.length > 0 && <ul className="account-progress-list">
      {page.items.map(({title, url, progress}) => <li key={progress.topic.id}>
        <h4><Link to={url}>{title}</Link></h4>
        {progress.total_skill_count === 0 ? <p className="identity-hint">Для темы пока не заданы основные навыки.</p> : <>
          <ProgressNumbers mastery={progress.mastery} confidence={progress.confidence}/>
          <p>Оценено основных навыков: {progress.assessed_skill_count} из {progress.total_skill_count}</p>
          {progress.assessed_skill_count === 0 && <p className="identity-hint">По основным навыкам пока нет оценённых работ.</p>}
        </>}
      </li>)}
    </ul>}
    <PageStatus page={page} empty="Опубликованных тем пока нет."/>
  </section>;
}

export function AccountProgress({gradeId}: {gradeId: string | number | null}) {
  const [revision, setRevision] = useState(0);
  return <div className="account-progress">
    <SkillProgressList refreshTopics={() => setRevision(value => value + 1)}/>
    <TopicProgressList key={`${gradeId ?? 'all'}-${revision}`} gradeId={gradeId}/>
  </div>;
}
