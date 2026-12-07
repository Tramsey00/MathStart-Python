import {useCallback, useEffect, useState} from 'react';
import {Link} from 'react-router';
import {createAttemptClient, type Attempt} from '../../shared/api/attempt-client';
import type {AttemptContracts} from '../../shared/api/generated/attempt-contracts';
import {RequestScope} from '../../shared/api/request-scope';
import {renderPracticeMath} from '../lesson-practice/practice-flow-editor';

type HistoryItem = AttemptContracts['list_attempt_history']['response']['data'][number];
const api = createAttemptClient();
const dateTime = new Intl.DateTimeFormat('ru-RU', {dateStyle: 'medium', timeStyle: 'short'});

function outcomeLabel(item: HistoryItem) {
  switch (item.result?.outcome) {
    case 'CORRECT':
      switch (item.eligibility?.reason) {
        case 'REVEAL_EXPOSURE': return 'Верно после показа решения';
        case 'HINT_EXPOSURE': return 'Верно с подсказкой';
        case 'ALREADY_CREDITED': return 'Верно, задание уже зачтено';
        default: return item.eligibility?.independent ? 'Решено самостоятельно' : 'Верно';
      }
    case 'WRONG': return 'Неверно';
    case 'UNSUPPORTED': return 'Этот ответ не удалось проверить';
    case 'INDETERMINATE': return 'Результат не определён';
  }
  switch (item.state) {
    case 'STARTED': return 'Черновик';
    case 'SUBMITTED': return 'На проверке';
    case 'REVIEWED': return 'Проверено';
    case 'ABANDONED': return 'Прервано';
    default: return 'Ответ проверен';
  }
}

function AttemptDetails({id}: {id: string}) {
  const [detail, setDetail] = useState<Attempt | 'loading' | 'error'>('loading');
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const request = new AbortController();
    void api.call('get_attempt', {id, signal: request.signal}).then(response => {
      if (!request.signal.aborted) {
        setDetail(response.ok && response.value.data.id === id ? response.value.data : 'error');
      }
    });
    return () => request.abort();
  }, [id, retry]);

  if (detail === 'loading') return <p role="status">Загружаем ваш ответ…</p>;
  if (detail === 'error') return <div>
    <p role="status">Не удалось загрузить ответ.</p>
    <button className="identity-secondary" type="button" onClick={() => {
      setDetail('loading');
      setRetry(current => current + 1);
    }}>Повторить</button>
  </div>;
  const answer = detail.draft.payload.answer;
  const hasAnswer = typeof answer === 'string' && answer.trim() !== '';
  const steps = detail.steps.map(step => ({
    id: step.step_id,
    text: step.raw_text ?? Object.values(step.payload).filter(value => typeof value === 'string').join('\n'),
  })).filter(step => step.text.trim());
  const solution = detail.draft.payload.solution;
  const written = typeof solution === 'string' ? solution : solutionText(solution);
  return <>
    {hasAnswer && <p className="account-attempt-answer"><strong>Ваш ответ</strong>{' '}{answer}</p>}
    {written && <p className="account-attempt-answer"><strong>Ваше решение</strong>{'\n'}{written}</p>}
    {steps.length > 0 && <><p><strong>Ваши шаги</strong></p><ol>
      {steps.map(step => <li className="account-attempt-answer" key={step.id}>
        {step.text}{detail.result?.first_error_step_id === step.id && <strong> — первый шаг с ошибкой</strong>}
      </li>)}
    </ol></>}
    {!hasAnswer && !written && steps.length === 0 && <p>Текст ответа отсутствует.</p>}
  </>;
}

function solutionText(value: unknown): string {
  if (!value || typeof value !== 'object' || !('paragraphs' in value) || !Array.isArray(value.paragraphs)) return '';
  return value.paragraphs.map(paragraph => {
    if (!Array.isArray(paragraph?.runs)) return '';
    return paragraph.runs.map((run: {text?: unknown; latex?: unknown} | null) => {
      if (typeof run?.text === 'string') return run.text;
      return typeof run?.latex === 'string' ? run.latex : '';
    }).join('');
  }).join('\n').trimEnd();
}

function AttemptHistoryRow({item}: {item: HistoryItem}) {
  const [expanded, setExpanded] = useState(false);
  const when = item.submitted_at ?? item.created_at;
  const label = outcomeLabel(item);
  return <li className="account-attempt-row">
    <div className="account-attempt-meta">
      <strong>{label}</strong>
      <time dateTime={when}>{dateTime.format(new Date(when))}</time>
    </div>
    <p className="account-attempt-statement">{renderPracticeMath(item.statement, true)}</p>
    <details onToggle={event => setExpanded(event.currentTarget.open)}>
      <summary>Подробности попытки</summary>
      {item.result?.safe_feedback && item.result.safe_feedback !== label && <p>{item.result.safe_feedback}</p>}
      {item.hint_recorded && item.eligibility?.reason !== 'HINT_EXPOSURE' && <p>Была подсказка.</p>}
      {item.solution_revealed && item.eligibility?.reason !== 'REVEAL_EXPOSURE' && <p>Решение было показано.</p>}
      {item.eligibility?.reason === 'REVEAL_EXPOSURE' && <p>Этот ответ не прибавил прогресс по навыку.</p>}
      {item.exercise_version.status === 'ARCHIVED' && <p>Архивная версия задания.</p>}
      {expanded && <AttemptDetails id={item.id}/>}
    </details>
  </li>;
}

export function AccountAttemptHistory({catalogueHref}: {catalogueHref: string}) {
  const [scope] = useState(() => new RequestScope());
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async (cursor: string | null) => {
    const request = scope.begin();
    setLoading(true);
    setFailed(false);
    const response = await api.call('list_attempt_history', {
      signal: request.signal, query: {page_size: 12, ...(cursor ? {cursor} : {})},
    });
    if (!request.isCurrent()) return;
    if (response.ok) {
      setItems(current => cursor ? [...current, ...response.value.data] : response.value.data);
      setNext(response.value.meta.pagination.next_cursor);
    } else {
      if (response.status === 401) {
        setItems([]);
        setNext(null);
      }
      setFailed(true);
    }
    setLoading(false);
  }, [scope]);

  useEffect(() => {
    void load(null);
    return () => scope.dispose();
  }, [load, scope]);

  return <section className="account-pane account-history" aria-label="Недавние попытки" aria-busy={loading}>
    {items.length > 0 && <ol className="account-attempt-list">
      {items.map(item => <AttemptHistoryRow item={item} key={item.id}/>)}
    </ol>}
    {loading && <p role="status">Загружаем попытки…</p>}
    {failed && <p role="status">Не удалось загрузить попытки.</p>}
    {(failed || next) && <button className="identity-secondary" type="button" disabled={loading}
      onClick={() => void load(next)}>{failed ? 'Повторить' : 'Показать ещё'}</button>}
    {!loading && !failed && items.length === 0 && <div>
      <p>Попыток пока нет.</p>
      <Link to={catalogueHref} className="identity-secondary">К учебным материалам</Link>
    </div>}
  </section>;
}
