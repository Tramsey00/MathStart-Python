import {useEffect, useRef, useState} from 'react';
import {createApiClient} from '../../shared/api/client';
import {isPublicExercise, isRetryPractice, type PublicExercise} from '../../shared/exercise/dispatcher';
import './adaptive.css';

type Item = {grade:number; title:string; url:string|null; result:keyof typeof labels|null};
export type Run = {error_count:number|null; policy:'general-v1'|'general-v2'; items:Item[]; grade:number|null; name:string|null; exercise:PublicExercise|null;
  end:'SUCCESS'|'LIMIT_REACHED'|'NO_CANDIDATE'|'ABANDONED'|null; back:string};
type Offer = {vid:string; name:string; grade:number; skill:string; exercise:string};
type Data = {token:string|null; run:Run|null; diagnostic:Run|null; offers:Offer[]};
type Action = 'confirm_skip'|'train'|'test'|'skip'|'next'|'abandon';
const api = createApiClient();
export const grades = [5,6,7,8,9,10];
export const labels = {correct:'Решено самостоятельно', wrong:'Ошибка · стоит повторить', help:'С помощью',
  skip:'Пропущено', unavailable:'Задание недоступно', unsupported:'Не удалось проверить'};
export const ends = {SUCCESS:'Два верных ответа подряд', LIMIT_REACHED:'Задания закончились',
  ABANDONED:'Вы завершили занятие досрочно', NO_CANDIDATE:'Больше нет подходящих новых заданий'};
const link = (v:unknown) => typeof v==='string' && /^\/materials(?:[/?]|$)/.test(v);
function validRun(r:Run|null) {
  return r===null || (r && ['general-v1','general-v2'].includes(r.policy) && link(r.back) && (r.name===null || typeof r.name==='string')
    && (r.end===null || Object.hasOwn(ends,r.end)) && (r.grade===null || grades.includes(r.grade))
    && (r.exercise===null || (isPublicExercise(r.exercise) && isRetryPractice(r.exercise)))
    && (r.name!==null ? r.error_count===null : r.error_count!==null &&
        Number.isInteger(r.error_count) && r.error_count>=0 && r.error_count<=10)
    && Array.isArray(r.items) && r.items.length <= (r.name ? 3 : 10)
    && r.items.every(i=>grades.includes(i.grade) && typeof i.title==='string'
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
    || !d.offers.every(o=>grades.includes(o.grade) && [o.name,o.vid,o.skill,o.exercise].every(v=>typeof v==='string'))) throw Error();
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
      if (action==='train' && updated.run?.name && !updated.run.end) location.assign('/account/#adaptive');
      if (action==='next' && updated.token===data.token && updated.run && !updated.run.end) {
        if (!updated.run.name && updated.run.exercise) return updated.token;
        setMessage('Сначала проверьте ответ или пропустите задание.');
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
  const [hidden,setHidden]=useState(false);
  if (!offer || hidden) return null;
  return <div className="adaptive-offer">
    <p>Все задания по навыку «{offer.name}» пройдены. Хотите повторить основы в 2–3 новых заданиях?</p>
    <button type="button" className="practice-primary identity-button" disabled={state.busy} onClick={()=>void state.send('train',offer.vid)}>Начать тренировку</button>
    <button type="button" onClick={()=>setHidden(true)}>Не сейчас</button>
    {state.message && <p role="status">{state.message}</p>}
  </div>;
}

export function LessonOffer({owner,vid}:{owner:string;vid:string}) {
  const state=useAdaptive(owner);
  return <OfferButton state={state} offer={state.data?.offers.find(o=>o.vid===vid)}/>;
}
