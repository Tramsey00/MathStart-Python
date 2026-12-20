import {safeRead} from '../../shared/api/safe-read';
import {useSession} from '../identity/session';
import {useEffect, useRef, useState} from 'react';
import {createApiClient} from '../../shared/api/client';
import {isPublicExercise, isRetryPractice, type PublicExercise} from '../../shared/exercise/dispatcher';
import {Dialog} from '@base-ui/react/dialog';
import {CompactMaterialsAction} from '../public-pages/home-materials-link';
import {useProgressSummary} from '../identity/progress-summary';
import './adaptive.css';

import type {HistoryItem} from '../identity/account-attempt-history';

type Item = {history?:HistoryItem|null; statement?:string|null; grade:number; title:string; url:string|null; result:keyof typeof labels|null};
type Score = {numerator:number; denominator:number; passed:boolean};
export const percent=(s:Score)=>Math.round(100*s.numerator/s.denominator)+'%';
const validScore=(s:Score|null)=>s===null || (s && Number.isInteger(s.numerator) && Number.isInteger(s.denominator)
  && s.denominator>0 && s.numerator>=0 && s.numerator<=s.denominator && s.passed===(2*s.numerator>=s.denominator));
export type Run = {correct_count?:number; planned?:number; previous?:PublicExercise[]; answered_correctly?:boolean[]; unassigned:number; score:Score|null; error_count:number|null; policy:'general-v1'|'general-v2'|'general-v3'|'training-v1'; items:Item[]; grade:number|null; name:string|null; exercise:PublicExercise|null;
  end:'FINISHED_EARLY'|'SUCCESS'|'LIMIT_REACHED'|'NO_CANDIDATE'|'ABANDONED'|null; back:string};
export const trainingHref='/account/?section=training#adaptive';
export type TrainingRecord = {id:string;grade:number;skill:string;name:string;at:string|null;score:Score|null;
  mastered:boolean;correct:number;details:{statement:string;answer:string|null;correct:boolean;result:Item['result']}[]};
export type Offer = {recommended?:boolean;mastery?:number;subject?:string;count?:number;resume:boolean; score:Score|null; theory:{title:string;url:string}[]; vid:string; name:string; grade:number; skill:string; exercise:string};
export type Data = {completed?:TrainingRecord[];token:string|null; run:Run|null; diagnostic:Run|null; offers:Offer[]};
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
      && Number.isInteger(r.correct_count) && r.answered_correctly.every(v=>typeof v==='boolean')))
    && r.items.every(i=>grades.includes(i.grade) && typeof i.title==='string'
      && (i.statement==null || typeof i.statement==='string')
      && (i.history==null || (typeof i.history.id==='string' && typeof i.history.statement==='string'
        && Number.isFinite(Date.parse(i.history.submitted_at ?? i.history.created_at)) && !!i.history.exercise_version))
      && (i.url===null || link(i.url)) && (i.result===null || Object.hasOwn(labels,i.result))));
}

async function exchange(owner:string, signal:AbortSignal, dashboard:boolean, body?:object):Promise<Data> {
  const headers:Record<string,string> = {'X-Practice-Owner':owner,Accept:'application/json'};
  if (body) {
    const csrf = await api.call('get_csrf',{signal});
    if (!csrf.ok) throw Error();
    headers['X-CSRFToken']=csrf.value.data.csrf_token;
    headers['Content-Type']='application/json';
  }
  const response = await safeRead('/api/v1/adaptive/'+(dashboard?'?view=training':''),{headers,signal,redirect:'error',cache:'no-store',
    method:body?'POST':'GET',body:JSON.stringify(body)});
  if (response.status===401) throw Error('session');
  if (response.status===409) throw Error('pending');
  if (!response.ok) throw Error();
  const payload = await response.json();
  const d:Data = payload.data;
  if (payload.meta?.version!=='http-v1' || !validRun(d.run) || !validRun(d.diagnostic)
    || !(d.token===null || typeof d.token==='string') || !Array.isArray(d.offers)
    || !d.offers.every(o=>validScore(o.score) && typeof o.resume==='boolean' && Array.isArray(o.theory)
      && o.theory.every(t=>link(t.url) && typeof t.title==='string') && grades.includes(o.grade) && [o.name,o.vid,o.skill,o.exercise].every(v=>typeof v==='string'))) throw Error();
  if (dashboard && (!d.offers.every(o=>typeof o.recommended==='boolean' && typeof o.subject==='string' && typeof o.mastery==='number'
      && o.mastery>=0 && o.mastery<=100 && (o.count===2 || o.count===3))
    || !Array.isArray(d.completed) || !d.completed.every(r=>grades.includes(r.grade) && validScore(r.score)
      && typeof r.name==='string' && typeof r.mastered==='boolean' && Number.isInteger(r.correct)
      && (r.at===null || Number.isFinite(Date.parse(r.at))) && Array.isArray(r.details)
      && r.details.every(t=>typeof t.statement==='string' && (t.answer===null || typeof t.answer==='string')
        && typeof t.correct==='boolean' && (t.result===null || Object.hasOwn(labels,t.result)))))) throw Error();
  return d;
}

export function useAdaptive(owner:string, dashboard=false) {
  const {refresh}=useProgressSummary();
  const [playing,showPlayer]=useState(()=>dashboard && location.hash==='#adaptive');
  function setPlaying(open:boolean) {
    showPlayer(open);
    if (dashboard) {
      history.replaceState(history.state,'',location.pathname+location.search+(open?'#adaptive':''));
      document.getElementById('identity-main')?.scrollIntoView({block:'start'});
    }
  }
  const session=useSession();
  const [retry,setRetry]=useState(0);
  const [loaded,setLoaded]=useState<{owner:string; dashboard:boolean; data:Data}>();
  const data=loaded?.owner===owner && loaded.dashboard===dashboard ? loaded.data : undefined;
  const lifetime=useRef<AbortController|null>(null);
  const sending=useRef(false);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  useEffect(()=>{
    const controller=new AbortController();
    lifetime.current=controller;
    setMessage('');
    setBusy(false);
    sending.current=false;
    exchange(owner,controller.signal,dashboard).then(data=>{
      if(!controller.signal.aborted)setLoaded({owner,dashboard,data});
    }).catch(error=>{
      if(controller.signal.aborted)return;
      setMessage('Не удалось загрузить занятие.');
      if(error instanceof Error && error.message==='session')void session.refresh();
    });
    return ()=>controller.abort();
  },[owner,dashboard,retry,session.refresh]);
  async function send(action:Action,vid?:string) {
    const signal=lifetime.current?.signal;
    if (!data || sending.current || !signal || signal.aborted) return;
    sending.current=true;
    setBusy(true);
    setMessage('');
    try {
      const updated=await exchange(owner,AbortSignal.any([signal,AbortSignal.timeout(25000)]),dashboard,{action,vid,token:data.token});
      if(signal.aborted)return;
      setLoaded({owner,dashboard,data:updated});
      if ((action==='train'||action==='repeat') && updated.run?.name && !updated.run.end) {
        if (dashboard) {setPlaying(true); void refresh()}
        else location.assign(trainingHref);
      }
      if (updated.run?.name && updated.run.end && data.token!==updated.token) void refresh();
      if (action==='next' && updated.token===data.token && updated.run && !updated.run.end) {
        if (!updated.run.name && updated.run.exercise) return updated.token;
        setMessage(updated.run.policy==='training-v1' ? 'Сначала проверьте ответ.' : 'Сначала проверьте ответ или пропустите задание.');
      }
    } catch (error) {
      if(signal.aborted)return;
      if(error instanceof Error && error.message==='session')void session.refresh();
      setMessage(error instanceof Error && error.message==='pending'
        ? 'Проверка ещё идёт. Дождитесь результата и снова нажмите «Далее».'
        : 'Не удалось обновить занятие. Проверьте соединение и повторите действие.');
    } finally {if(!signal.aborted){sending.current=false;setBusy(false)}}
  }
  return {data,busy,message,send,playing,setPlaying,reload:()=>setRetry(n=>n+1)};
}

export function AdaptiveRecovery({state}:{state:AdaptiveState}) {
  return <div>
    <p role="status">{state.message}</p>
    <button className="identity-secondary" type="button" onClick={state.reload}>Повторить</button>
  </div>;
}

export type AdaptiveState=ReturnType<typeof useAdaptive>;

export function TrainingAction({children,onClick,disabled=false}:{children:string;onClick:()=>void;disabled?:boolean}) {
  return <button className="training-action" type="button" disabled={disabled} onClick={onClick}>
    <CompactMaterialsAction>{children}</CompactMaterialsAction>
  </button>;
}

export function OfferButton({state, offer, mode='inline'}:{state:AdaptiveState;offer?:Offer|undefined;mode?:'inline'|'start'|'repeat'}) {
  const cancel=useRef<HTMLButtonElement>(null);
  if (!offer) return null;
  const score=offer.score;
  const occupied=state.data?.run && !state.data.run.end && !offer.resume;
  if (mode==='start' && offer.resume) return <TrainingAction onClick={()=>state.setPlaying(true)}>Продолжить</TrainingAction>;
  if (mode!=='inline' && occupied) return <button type="button" className="identity-secondary"
    disabled title="Сначала завершите текущее занятие">{mode==='start'?'Начать тренировку':'Пройти заново'}</button>;
  if (mode==='start' && !score) return <TrainingAction disabled={state.busy}
    onClick={()=>void state.send('train',offer.vid)}>Начать тренировку</TrainingAction>;
  return <div className={mode==='inline'?'adaptive-offer':'training-repeat'}>
    {mode==='inline' && score && <p>Последняя тренировка · {percent(score)} · {score.passed?'пройдена':'ниже порога'}</p>}
    {occupied && <a href={state.data?.run?.name ? trainingHref : '/account/#adaptive'}>Сначала завершите текущее занятие</a>}
    {mode==='inline' && offer.resume && <a href={trainingHref} className="identity-button">Продолжить тренировку</a>}
    {occupied ? null : score || offer.resume || mode==='repeat' ? <Dialog.Root>
        <Dialog.Trigger className={mode==='start'?'training-action':'identity-secondary'} disabled={state.busy}>
          {mode==='start'?<CompactMaterialsAction>Начать тренировку</CompactMaterialsAction>:'Пройти заново'}
        </Dialog.Trigger>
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
                onClick={()=>void state.send(score || offer.resume ? 'repeat' : 'train',offer.vid)}>Начать заново</Dialog.Close>
            </div>
          </Dialog.Popup>
        </Dialog.Portal>
      </Dialog.Root> : <>
        <p>Закрепите навык и повысьте результат до 100</p>
        <button type="button" className="practice-primary identity-button" disabled={state.busy}
          onClick={()=>void state.send('train',offer.vid)}>Пройти тренировку</button>
      </>}
    {mode==='inline' && state.message && <p role="status">{state.message}</p>}
  </div>;
}

export function LessonOffer({owner,vid}:{owner:string;vid:string}) {
  const state=useAdaptive(owner);
  if (!state.data && state.message) return <AdaptiveRecovery state={state}/>;
  return <OfferButton state={state} offer={state.data?.offers.find(o=>o.vid===vid && (!o.score?.passed || o.resume))}/>;
}
