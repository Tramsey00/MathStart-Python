import {useEffect, useRef, useState} from 'react';
import {createApiClient} from '../../shared/api/client';
import {isPublicExercise, isRetryPractice, type PublicExercise} from '../../shared/exercise/dispatcher';
import {Dialog} from '@base-ui/react/dialog';
import './adaptive.css';

import type {HistoryItem} from '../identity/account-attempt-history';

type Item = {history?:HistoryItem|null; statement?:string|null; grade:number; title:string; url:string|null; result:keyof typeof labels|null};
type Score = {numerator:number; denominator:number; passed:boolean};
export const percent=(s:Score)=>Math.round(100*s.numerator/s.denominator)+'%';
const validScore=(s:Score|null)=>s===null || (s && Number.isInteger(s.numerator) && Number.isInteger(s.denominator)
  && s.denominator>0 && s.numerator>=0 && s.numerator<=s.denominator && s.passed===(2*s.numerator>=s.denominator));
export type Run = {planned?:number; previous?:PublicExercise[]; answered_correctly?:boolean[]; unassigned:number; score:Score|null; error_count:number|null; policy:'general-v1'|'general-v2'|'general-v3'|'training-v1'; items:Item[]; grade:number|null; name:string|null; exercise:PublicExercise|null;
  end:'FINISHED_EARLY'|'SUCCESS'|'LIMIT_REACHED'|'NO_CANDIDATE'|'ABANDONED'|null; back:string};
type Offer = {resume:boolean; score:Score|null; theory:{title:string;url:string}[]; vid:string; name:string; grade:number; skill:string; exercise:string};
type Data = {token:string|null; run:Run|null; diagnostic:Run|null; offers:Offer[]};
type Action = 'repeat'|'finish'|'confirm_skip'|'train'|'test'|'skip'|'next'|'abandon';
const api = createApiClient();
export const grades = [5,6,7,8,9,10];
export const labels = {revealed:'Ответ раскрыт', correct:'Решено самостоятельно', wrong:'Ошибка · стоит повторить', help:'С помощью',
  skip:'Пропущено', unavailable:'Задание недоступно', unsupported:'Не удалось проверить'};
export const ends = {FINISHED_EARLY:'Диагностика завершена досрочно', SUCCESS:'Два верных ответа подряд', LIMIT_REACHED:'Задания закончились',
  ABANDONED:'Вы завершили занятие досрочно', NO_CANDIDATE:'Больше нет подходящих новых заданий'};
const link = (v:unknown) => typeof v==='string' && /^\/materials(?:[/?]|$)/.test(v);
function validRun(r:Run|null) {
  return r===null || (r && ['general-v1','general-v2','general-v3','training-v1'].includes(r.policy)
    && validScore(r.score) && Number.isInteger(r.unassigned) && r.unassigned>=0 && link(r.back) && (r.name===null || typeof r.name==='string')
    && (r.end===null || Object.hasOwn(ends,r.end)) && (r.grade===null || grades.includes(r.grade))
    && (r.exercise===null || (isPublicExercise(r.exercise) && isRetryPractice(r.exercise)))
    && (r.name!==null ? r.error_count===null : r.error_count!==null &&
        Number.isInteger(r.error_count) && r.error_count>=0 && r.error_count<=10)
    && Array.isArray(r.items) && r.items.length <= (r.name ? 3 : 10)
    && (r.policy!=='training-v1' || ((r.planned===2 || r.planned===3) && r.items.length<=r.planned
      && Array.isArray(r.previous) && r.previous.length===(r.end ? 0 : r.items.length-1)
      && r.previous.every(e=>isPublicExercise(e) && isRetryPractice(e))
      && Array.isArray(r.answered_correctly) && r.answered_correctly.length===r.items.length
      && r.answered_correctly.every(v=>typeof v==='boolean')))
    && r.items.every(i=>grades.includes(i.grade) && typeof i.title==='string'
      && (i.statement==null || typeof i.statement==='string')
      && (i.history==null || (typeof i.history.id==='string' && typeof i.history.statement==='string'
        && Number.isFinite(Date.parse(i.history.submitted_at ?? i.history.created_at)) && !!i.history.exercise_version))
      && (i.url===null || link(i.url)) && (i.result===null || Object.hasOwn(labels,i.result))));
}

async function exchange(owner:string, signal:AbortSignal, body?:object):Promise<Data> {
  const headers:Record<string,string> = {'X-Practice-Owner':owner,Accept:'application/json'};
  if (body) {
    const csrf = await api.call('get_csrf',{signal});
    if (!csrf.ok) throw Error();
    headers['X-CSRFToken']=csrf.value.data.csrf_token;
    headers['Content-Type']='application/json';
  }
  const response = await fetch('/api/v1/adaptive/',{headers,signal,redirect:'error',cache:'no-store',
    method:body?'POST':'GET',body:JSON.stringify(body)});
  if (response.status===409) throw Error('pending');
  if (!response.ok) throw Error();
  const payload = await response.json();
  const d:Data = payload.data;
  if (payload.meta?.version!=='http-v1' || !validRun(d.run) || !validRun(d.diagnostic)
    || !(d.token===null || typeof d.token==='string') || !Array.isArray(d.offers)
    || !d.offers.every(o=>validScore(o.score) && typeof o.resume==='boolean' && Array.isArray(o.theory)
      && o.theory.every(t=>link(t.url) && typeof t.title==='string') && grades.includes(o.grade) && [o.name,o.vid,o.skill,o.exercise].every(v=>typeof v==='string'))) throw Error();
  return d;
}

export function useAdaptive(owner:string) {
  const [data,setData]=useState<Data>();
  const sending=useRef(false);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  useEffect(()=>{
    const controller=new AbortController();
    exchange(owner,controller.signal).then(d=>{if(!controller.signal.aborted)setData(d)})
      .catch(()=>{if(!controller.signal.aborted)setMessage('Не удалось загрузить занятие. Обновите страницу.')});
    return ()=>controller.abort();
  },[owner]);
  async function send(action:Action,vid?:string) {
    if (!data || sending.current) return;
    sending.current=true;
    setBusy(true);
    setMessage('');
    try {
      const updated=await exchange(owner,AbortSignal.timeout(25000),{action,vid,token:data.token});
      setData(updated);
      if ((action==='train'||action==='repeat') && updated.run?.name && !updated.run.end) location.assign('/account/#adaptive');
      if (action==='next' && updated.token===data.token && updated.run && !updated.run.end) {
        if (!updated.run.name && updated.run.exercise) return updated.token;
        setMessage(updated.run.policy==='training-v1' ? 'Сначала проверьте ответ.' : 'Сначала проверьте ответ или пропустите задание.');
      }
    } catch (error) {
      setMessage(error instanceof Error && error.message==='pending'
        ? 'Проверка ещё идёт. Дождитесь результата и снова нажмите «Далее».'
        : 'Не удалось обновить занятие. Проверьте соединение и повторите действие.');
    } finally {sending.current=false;setBusy(false)}
  }
  return {data,busy,message,send};
}

export function OfferButton({state, offer}:{state:ReturnType<typeof useAdaptive>;offer?:Offer|undefined}) {
  const cancel=useRef<HTMLButtonElement>(null);
  if (!offer) return null;
  const score=offer.score;
  const occupied=state.data?.run && !state.data.run.end && !offer.resume;
  return <div className="adaptive-offer">
    {score && <p>Последняя тренировка · {percent(score)} · {score.passed?'пройдена':'ниже порога'}</p>}
    {occupied && <a href="/account/#adaptive">Сначала завершите текущее занятие</a>}
    {offer.resume && <a href="/account/#adaptive" className="identity-button">Продолжить тренировку</a>}
    {occupied ? null : score || offer.resume ? <Dialog.Root>
        <Dialog.Trigger className="identity-secondary" disabled={state.busy}>Пройти заново</Dialog.Trigger>
        <Dialog.Portal>
          <Dialog.Backdrop className="adaptive-shade"/>
          <Dialog.Popup className="adaptive-confirm" initialFocus={cancel}>
            <Dialog.Title>Повторить тренировку?</Dialog.Title>
            <Dialog.Description>Перед новой попыткой рекомендуем освежить теорию по этому навыку.</Dialog.Description>
            <nav aria-label="Повторить теорию">
              {offer.theory.map(t=><a href={t.url} key={t.url}>Повторить теорию{offer.theory.length>1?' · '+t.title:''}</a>)}
            </nav>
            <div>
              <Dialog.Close ref={cancel} className="identity-secondary">Отмена</Dialog.Close>
              <Dialog.Close className="identity-button" disabled={state.busy}
                onClick={()=>void state.send('repeat',offer.vid)}>Начать заново</Dialog.Close>
            </div>
          </Dialog.Popup>
        </Dialog.Portal>
      </Dialog.Root> : <>
        <p>Закрепите навык и повысьте результат до 100</p>
        <button type="button" className="practice-primary identity-button" disabled={state.busy}
          onClick={()=>void state.send('train',offer.vid)}>Пройти тренировку</button>
      </>}
    {state.message && <p role="status">{state.message}</p>}
  </div>;
}

export function LessonOffer({owner,vid}:{owner:string;vid:string}) {
  const state=useAdaptive(owner);
  return <OfferButton state={state} offer={state.data?.offers.find(o=>o.vid===vid && (!o.score?.passed || o.resume))}/>;
}
