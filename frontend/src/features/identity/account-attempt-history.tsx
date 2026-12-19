import {safeRead} from '../../shared/api/safe-read';
import {AccountDisclosure} from './account-disclosure';
import {useCallback, useEffect, useState, type ReactNode} from 'react';
import {Link} from 'react-router';
import {createAttemptClient, type Attempt} from '../../shared/api/attempt-client';
import type {AttemptContracts} from '../../shared/api/generated/attempt-contracts';
import {RequestScope} from '../../shared/api/request-scope';
import {PracticeFeedback, renderPracticeMath, type PracticeAnalysis} from '../lesson-practice/practice-flow-editor';

export type HistoryItem = AttemptContracts['list_attempt_history']['response']['data'][number];
const api = createAttemptClient();
const dayLabel = new Intl.DateTimeFormat('ru-RU', {dateStyle:'long',timeZone:'Europe/Moscow'});
const clock = new Intl.DateTimeFormat('ru-RU', {timeStyle:'short',timeZone:'Europe/Moscow'});

function groupDays(items:HistoryItem[]) {
  const groups:{day:string;rows:HistoryItem[]}[]=[];
  for(const item of items) {
    const day=dayLabel.format(new Date(item.submitted_at ?? item.created_at));
    const group=groups.at(-1);
    if(group?.day===day)group.rows.push(item);
    else groups.push({day,rows:[item]});
  }
  return groups;
}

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

function SavedAnalysis({id, version, analysis, onLoad}: {
  id: string; version: string; analysis: PracticeAnalysis | null; onLoad: (value: PracticeAnalysis) => void;
}) {
  useEffect(() => {
    const controller = new AbortController();
    const path = '/api/v1/practice/' + encodeURIComponent(version) + '/submitted/analysis/?attempt_id=' + encodeURIComponent(id);
    void safeRead(path, {signal: controller.signal, credentials: 'same-origin', cache: 'no-store', redirect: 'error'})
      .then(response => response.ok ? response.json() : null)
      .then(body => {
        if (!controller.signal.aborted && typeof body?.data?.analysis?.explanation === 'string') {
          onLoad(body.data.analysis);
        }
      }).catch(() => { /* Keep the attempt readable if optional feedback is unavailable. */ });
    return () => controller.abort();
  }, [id, version, onLoad]);
  return analysis && <PracticeFeedback analysis={analysis}/>;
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

export function AttemptHistoryRow({item, topic, showDate=false, includeAnalysis=false}: {
  item: HistoryItem; topic?: ReactNode; showDate?: boolean; includeAnalysis?: boolean;
}) {
  const when = item.submitted_at ?? item.created_at;
  const label = outcomeLabel(item);
  const [analysis, setAnalysis] = useState<PracticeAnalysis | null>(null);
  const feedback = item.result?.safe_feedback;
  const duplicate = analysis?.explanation && feedback === 'Итоговый ответ неверен. Проверьте решение.';
  const reason=item.eligibility?.reason;
  const correct=item.result?.outcome==='CORRECT';
  const tone=correct ? reason==='REVEAL_EXPOSURE'?'reveal':reason==='HINT_EXPOSURE'?'hint':
    item.eligibility?.independent?'solo':'repeat':item.result?.outcome==='WRONG'?'wrong':'other';
  return <HistoryRow tone={tone} label={label} when={when} showDate={showDate}
    statement={item.statement} topic={topic} note={
      !correct && (item.hint_recorded || item.solution_revealed) &&
      <small>{[item.hint_recorded && 'Была подсказка',item.solution_revealed && 'Показано решение'].filter(Boolean).join(' · ')}</small>}>
      {feedback && feedback !== label && !duplicate && <p>{feedback}</p>}
      {item.hint_recorded && item.eligibility?.reason !== 'HINT_EXPOSURE' && <p>Была подсказка.</p>}
      {item.solution_revealed && item.eligibility?.reason !== 'REVEAL_EXPOSURE' && <p>Решение было показано.</p>}
      {item.eligibility?.reason === 'REVEAL_EXPOSURE' && <p>Этот ответ не прибавил прогресс по навыку.</p>}
      {item.exercise_version.status === 'ARCHIVED' && <p>Архивная версия задания.</p>}
      <AttemptDetails id={item.id}/>
      {includeAnalysis && item.result?.outcome === 'WRONG' && <SavedAnalysis key={item.id} id={item.id}
        version={item.exercise_version.id} analysis={analysis} onLoad={setAnalysis}/>}
  </HistoryRow>;
}

export function HistoryRow({tone,label,when,showDate,statement,topic,note,children}: {
  tone:'solo'|'repeat'|'wrong'|'other'|'hint'|'reveal';
  label:string; when?:string; showDate?:boolean; statement?:string|null|undefined;
  topic?:ReactNode; note?:ReactNode; children?:ReactNode;
}) {
  const icon={
    solo:'M5 12l5 5L20 6',repeat:'M3 12l5 5L19 6M13 17l7-7',
    wrong:'m6 6 12 12M6 18 18 6',other:'M12 5v7l5 3',
    hint:'M9 17c0-4-4-4-4-9a7 7 0 0 1 14 0c0 5-4 5-4 9H9Zm1 4h4',
    reveal:'M2 12Q12 -3 22 12Q12 27 2 12Zm7 0a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
  }[tone];
  return <li className="account-attempt-row" data-tone={tone}>
    <div className="account-attempt-meta">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icon}/></svg>
      <strong>{label}</strong>
      {when && <time dateTime={when}>
        {showDate && dayLabel.format(new Date(when))+' · '}{clock.format(new Date(when))}
      </time>}
    </div>
    {note}
    {topic && <small>{topic}</small>}
    {statement && <div className="account-attempt-statement">{renderPracticeMath(statement, true)}</div>}
    {children && <AccountDisclosure className="attempt-disclosure" label="Подробности попытки">
      <div className="attempt-detail">{children}</div>
    </AccountDisclosure>}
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
    {groupDays(items).map(({day,rows})=><section className="attempt-day" key={rows[0]!.id}>
      <h3>{day}</h3>
      <ol className="account-attempt-list">
        {rows.map(item => <AttemptHistoryRow item={item} key={item.id} includeAnalysis/>)}
      </ol>
    </section>)}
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
