import {AccountDisclosure} from './account-disclosure';
import {useCallback, useEffect, useState} from 'react';
import {Link} from 'react-router';
import {createAttemptClient, type Attempt} from '../../shared/api/attempt-client';
import type {AttemptContracts} from '../../shared/api/generated/attempt-contracts';
import {RequestScope} from '../../shared/api/request-scope';
import {renderPracticeMath} from '../lesson-practice/practice-flow-editor';

type HistoryItem = AttemptContracts['list_attempt_history']['response']['data'][number];
const api = createAttemptClient();
const dayLabel = new Intl.DateTimeFormat('ru-RU', {dateStyle:'long',timeZone:'Europe/Moscow'});
const clock = new Intl.DateTimeFormat('ru-RU', {timeStyle:'short',timeZone:'Europe/Moscow'});

// One displacement field for all day headings. The red and green channels
// encode the inward normal of the rounded edge. The centre stays neutral.
function DayGlassFilter() {
  const [map,setMap]=useState('');
  useEffect(()=>{
    if (!CSS.supports('backdrop-filter','url("#history-glass")')) return;
    const canvas=document.createElement('canvas');
    const width=canvas.width=220, height=canvas.height=44;
    const ctx=canvas.getContext('2d');
    if (!ctx) return;
    const image=ctx.createImageData(width,height);
    for(let y=0;y<height;y++) for(let x=0;x<width;x++) {
      const dx=x+.5-width/2, dy=y+.5-height/2;
      const nx=Math.sign(dx)*Math.max(0,Math.abs(dx)-(width-height)/2);
      const radius=Math.hypot(nx,dy);
      const depth=Math.max(0,height/2-radius);
      const bend=124*Math.pow(Math.max(0,1-depth/9),2)/radius;
      const i=4*(y*width+x);
      image.data[i]=128-nx*bend;
      image.data[i+1]=128-dy*bend;
      image.data[i+3]=255;
    }
    ctx.putImageData(image,0,0);
    setMap(canvas.toDataURL());
  },[]);
  return <svg width="0" height="0" aria-hidden="true" style={{position:'absolute'}}>
    <defs>
      <filter id="history-glass" x="0%" y="0%" width="100%" height="100%" colorInterpolationFilters="sRGB">
        <feGaussianBlur stdDeviation="1.6" result="soft"/>
        {map && <>
          <feImage href={map} width="100%" height="100%" preserveAspectRatio="none" result="rim"/>
          <feDisplacementMap in="soft" in2="rim" scale="16" xChannelSelector="R" yChannelSelector="G"/>
        </>}
      </filter>
    </defs>
  </svg>;
}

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
  const when = item.submitted_at ?? item.created_at;
  const label = outcomeLabel(item);
  const reason=item.eligibility?.reason;
  const correct=item.result?.outcome==='CORRECT';
  const tone=correct ? reason==='REVEAL_EXPOSURE'?'reveal':reason==='HINT_EXPOSURE'?'hint':
    item.eligibility?.independent?'solo':'repeat':item.result?.outcome==='WRONG'?'wrong':'other';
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
      <time dateTime={when}>{clock.format(new Date(when))}</time>
    </div>
    {!correct && (item.hint_recorded || item.solution_revealed) &&
      <small>{[item.hint_recorded && 'Была подсказка',item.solution_revealed && 'Показано решение'].filter(Boolean).join(' · ')}</small>}
    <div className="account-attempt-statement">{renderPracticeMath(item.statement, true)}</div>
    <AccountDisclosure className="attempt-disclosure" label={<>
      Подробности попытки
      <svg className="attempt-chevron" width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path d="m3 6 5 5 5-5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"/>
      </svg>
    </>}>
      <div className="attempt-detail">
      {item.result?.safe_feedback && item.result.safe_feedback !== label && <p>{item.result.safe_feedback}</p>}
      {item.hint_recorded && item.eligibility?.reason !== 'HINT_EXPOSURE' && <p>Была подсказка.</p>}
      {item.solution_revealed && item.eligibility?.reason !== 'REVEAL_EXPOSURE' && <p>Решение было показано.</p>}
      {item.eligibility?.reason === 'REVEAL_EXPOSURE' && <p>Этот ответ не прибавил прогресс по навыку.</p>}
      {item.exercise_version.status === 'ARCHIVED' && <p>Архивная версия задания.</p>}
      <AttemptDetails id={item.id}/>
      </div>
    </AccountDisclosure>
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
    {items.length>0 && <DayGlassFilter/>}
    {groupDays(items).map(({day,rows})=><section className="attempt-day" key={rows[0]!.id}>
      <div className="attempt-day-heading">
      <h3>
        <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="1.7" strokeLinecap="round" aria-hidden="true">
          <rect x="3" y="5" width="18" height="16" rx="4"/>
          <path d="M7.5 3v4m9-4v4M3 10h18m-13 5 2.5 2.5L16 13"/>
        </svg>
        {day}
      </h3>
      </div>
      <ol className="account-attempt-list">
        {rows.map(item => <AttemptHistoryRow item={item} key={item.id}/>)}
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
