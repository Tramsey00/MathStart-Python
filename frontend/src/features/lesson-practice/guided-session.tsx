import {useCallback, useEffect, useRef, useState} from 'react';
import {useSearchParams} from 'react-router';
import {api, useSession, type User} from '../identity/session';
import {useProgressSummary} from '../identity/progress-summary';
import {DiagnosticSessionResponse, PracticeSessionResponse, SessionOptionsResponse} from '../../shared/api/generated/adaptive-validators.mjs';
import {isPublicExercise, isRetryPractice, type PublicExercise} from '../../shared/exercise/dispatcher';
import {PracticeEditor} from './practice-editor';
import {exerciseForm} from './exercise-contract';
import {PracticeFlowEditor, renderPracticeMath} from './practice-flow-editor';
import {BankFigure} from './bank-figure';
import './lesson-practice.css';
import './practice-workspace.css';
import './guided-session.css';

type Kind = 'practice' | 'diagnostics';
type Options = Record<Kind, string|null> & {skill_codes:string[]};
type Item = {id:string; name:string; answered:boolean; pending:boolean; exercise:PublicExercise|null; attempt_id:string|null};
type Cycle = {
  id:string; current_item:Item|null; item_count:number; exit_reason:string|null;
  selection_reason?:string; return_route?:{url:string;reason:string}; skill_itinerary?:string[];
  results:{name:string;outcome:string;practice?:{skill:string;topic:string;slug:string;exercise:string}}[];
};
const reasons:Record<string,string> = {
  WEAK_PREREQUISITE:'В этом навыке были ошибки. Он понадобится в исходной теме.',
  LOW_CONFIDENCE_DIAGNOSTIC:'Проверим навык, который понадобится в исходной теме. По нему пока мало данных.',
  REPEAT_POOL_EXHAUSTED:'Новых подходящих заданий пока нет. Повтор не добавит баллов за уже зачтённый ответ.',
  TARGET:'Это задание проверяет навык из выбранной темы.',
};
const results:Record<string,string> = {
  CORRECT:'Верно, самостоятельно', WRONG:'Стоит потренироваться', SKIP:'Пропущено',
  REVEALED:'Решение открыто', HELP:'С помощью', REPEAT:'Верный повтор',
  ARCHIVED:'Задание снято с публикации', UNSUPPORTED:'Запись не удалось проверить',
  INDETERMINATE:'Недостаточно данных',
};

async function request<T>(owner:string, path:string, validate:(value:unknown)=>boolean,
                          body?:object, key?:string):Promise<T> {
  const signal = AbortSignal.timeout(25000);
  const headers:Record<string,string> = {'X-Practice-Owner':owner,Accept:'application/json'};
  if (body && key) {
    const csrf = await api.call('get_csrf',{signal});
    if (!csrf.ok) throw Error();
    headers['X-CSRFToken'] = csrf.value.data.csrf_token;
    headers['Content-Type'] = 'application/json';
    headers['Idempotency-Key'] = key;
  }
  const response = await fetch('/api/v1/'+path,{headers,signal,credentials:'same-origin',cache:'no-store',
    redirect:'error',...(body ? {method:'POST',body:JSON.stringify(body)} : {})});
  if (!response.ok) throw Error(String(response.status));
  const value = await response.json();
  if (!validate(value)) throw Error();
  return value.data;
}

export default function GuidedSession({kind,user}:{kind:Kind;user:User}) {
  const [params,setParams] = useSearchParams();
  const {refresh} = useSession();
  const progress = useProgressSummary();
  const owner = String(user.id);
  const diagnostic = kind === 'diagnostics';
  const base = kind+'/sessions/';
  const validate = diagnostic ? DiagnosticSessionResponse : PracticeSessionResponse;
  const [options,setOptions] = useState<Options>();
  const [cycle,setCycle] = useState<Cycle>();
  const [busy,setBusy] = useState(true);
  const [error,setError] = useState('');
  const [answered,setAnswered] = useState('');
  const pending = useRef<{path:string;body:object;key:string} | null>(null);
  const generation = useRef(0);
  const task = useRef<HTMLHeadingElement>(null);
  const sid = params.get('session');
  const current = cycle?.current_item;
  const markAnswered = useCallback(()=>setAnswered(current?.id ?? ''),[current?.id]);
  const exercise = current?.exercise;
  const form = exercise && exerciseForm(exercise);
  const target = params.get('skill');
  const back = cycle?.return_route;
  const done = cycle?.exit_reason;
  const limit = diagnostic ? cycle?.skill_itinerary?.length ?? options?.skill_codes.length ?? 10 : 7;
  const onSessionChange = () => { void refresh(); };

  async function load() {
    const seq = ++generation.current;
    pending.current = null;
    setError(''); setBusy(true);
    try {
      let id = sid;
      if (!id) {
        const o = await request<Options>(owner,'learning-sessions/',SessionOptionsResponse);
        if (seq !== generation.current) return;
        setOptions(o);
        id = o[kind];
      }
      if (id) {
        const data = await request<Cycle>(owner,base+encodeURIComponent(id)+'/',validate);
        if (seq === generation.current) setCycle(data);
      } else setCycle(undefined);
    } catch {
      if (seq === generation.current) setError('Не удалось восстановить занятие. Проверьте соединение.');
    } finally { if (seq === generation.current) setBusy(false); }
  }
  useEffect(()=>{
    void load();
    return ()=>{ generation.current++; };
  },[sid,kind,owner]);
  useEffect(()=>{ task.current?.focus(); },[current?.id,done]);

  async function act(path:string, body:object) {
    if (busy) return;
    const seq = ++generation.current;
    const action = pending.current ?? {path,body,key:crypto.randomUUID()};
    pending.current = action;
    setBusy(true); setError('');
    try {
      const data = await request<Cycle>(owner,action.path,validate,action.body,action.key);
      if (generation.current !== seq) return;
      pending.current = null;
      setCycle(data);
      if (!sid) setParams({section:kind,session:data.id},{replace:true});
      if (data.exit_reason) void progress.refresh();
    } catch (e) {
      if (generation.current !== seq) return;
      if (e instanceof Error && ['400','404','409'].includes(e.message)) {
        pending.current = null;
        setError('Состояние занятия изменилось. Загрузите текущие данные.');
      } else setError('Ответ сервера не получен. Повторите запрос после подключения.');
    } finally { if (generation.current === seq) setBusy(false); }
  }

  async function complete() {
    if (!user.selected_grade_id || user.onboarding_complete) return;
    setBusy(true);
    const result = await api.call('complete_onboarding',{body:{selected_grade_id:user.selected_grade_id,
      mode:'DIAGNOSTIC'},idempotencyKey:'diagnostic-'+cycle?.id});
    if (result.ok) await refresh();
    else setError('Не удалось сохранить выбор. Попробуйте ещё раз.');
    setBusy(false);
  }

  const checked = current && (current.answered || current.id === answered);
  const empty = diagnostic && !options?.skill_codes.length;
  const finish = done === 'ABANDONED' ? 'Занятие остановлено' : done === 'NO_CANDIDATE'
    ? 'Подходящих заданий больше нет' : diagnostic ? 'Итоги диагностики'
    : done === 'SUCCESS' ? 'Цель тренировки достигнута' : 'Достигнут лимит в семь заданий';
  return <section className="account-pane guided" aria-busy={busy}>
    {busy && <p role="status">Загружаем занятие…</p>}
    {error && <div role="alert"><p>{error}</p>
      <button className="identity-secondary" disabled={busy} onClick={()=>{
        const action = pending.current;
        if (action) void act(action.path,action.body); else void load();
      }}>Повторить запрос</button></div>}
    {!cycle && options && !error && <>
      <h3>{diagnostic ? 'Что стоит повторить?' : 'Короткая тренировка'}</h3>
      <p>{diagnostic ? empty ? 'Для выбранного класса сейчас нет подходящих заданий. Можно продолжить обучение без диагностики.'
        : 'До '+limit+' заданий покажут, что уже получается и где нужна практика. Трудное задание можно пропустить без штрафа.'
        : target ? 'До семи заданий по вашей теме и навыкам, которые для неё нужны. После тренировки можно вернуться к уроку.'
        : 'Незавершённых тренировок нет. Выберите тему в материалах и откройте раздел «Практика».'}</p>
      {!empty && (diagnostic || target) && <button className="identity-button" disabled={busy}
        onClick={()=>void act(base,diagnostic ? {skill_codes:options.skill_codes} :
          {target_skill_code:target,origin_exercise_id:params.get('exercise'),origin_topic:{id:params.get('topic'),slug:params.get('slug')}})}>
        {diagnostic ? 'Начать диагностику' : 'Начать тренировку'}</button>}
    </>}
    {current && cycle && <>
      {options?.[kind] && !sid && <p role="status">Продолжаем незавершённое занятие.</p>}
      <div className="guided-counter">Задание {cycle.item_count} из {limit}</div>
      <h3 ref={task} tabIndex={-1}>{current.name}</h3>
      {!diagnostic && <p>{reasons[cycle.selection_reason ?? '']}</p>}
      <progress value={cycle.item_count} max={limit} aria-label="Номер задания"/>
      <div key={current.id} className="practice-section practice-workspace guided-work">
        {!exercise ? <p>Задание снято с публикации. Перейдите к следующему.</p>
         : !isPublicExercise(exercise) ? <p>Эта форма ответа пока недоступна.</p>
         : <article className="practice-workspace-task practice-flow-card" data-practice-retry="">
          <header className="practice-workspace-prompt"><h3>{renderPracticeMath(exercise.statement,true)}</h3>
            {exercise.practice_card?.figure && <BankFigure figure={exercise.practice_card.figure}/>}</header>
          {isRetryPractice(exercise) ?
            <PracticeFlowEditor owner={owner} exercise={exercise} itemId={current.id} open
              onAnswered={markAnswered} onSessionChange={onSessionChange}/> :
            form && current.attempt_id ? <PracticeEditor exercise={exercise} owner={owner} form={form}
              guidedId={current.attempt_id} login="/auth" onAnswered={markAnswered} onSessionChange={onSessionChange}/>
              : <p>Эта форма ответа пока недоступна.</p>}
        </article>}
      </div>
      <div className="guided-controls">
        <button className={checked ? 'identity-button':'identity-secondary'} disabled={busy || !!error}
          onClick={()=>void act(base+cycle.id+'/next/',{current_item_id:current.id,action:checked || !exercise?'ADVANCE':'SKIP'})}>
          {!checked && exercise ? 'Пропустить' : cycle.item_count === limit ? 'Завершить' : 'Следующее задание'}</button>
        <button className="identity-secondary" disabled={busy || !!error}
          onClick={()=>void act(base+cycle.id+'/finish/',{reason:'ABANDONED'})}>Завершить досрочно</button>
      </div>
    </>}
    {cycle && done && <>
      <h3 ref={task} tabIndex={-1}>{finish}</h3>
      {cycle.results.length > 0 && <ul>{cycle.results.map((r,i)=><li key={i}>{r.name} <strong>{results[r.outcome]}</strong>
        {r.practice && <a href={'/account/?'+new URLSearchParams({section:'practice',...r.practice})}>Потренироваться</a>}
      </li>)}</ul>}
      {(!cycle.results.length || cycle.results.some(r=>!['CORRECT','WRONG'].includes(r.outcome))) &&
        <p>По заданиям без самостоятельной проверки нельзя уверенно судить о знании темы.</p>}
      {diagnostic && !user.onboarding_complete && done !== 'ABANDONED' && done !== 'NO_CANDIDATE'
        && <button className="identity-button" disabled={busy} onClick={()=>void complete()}>Завершить настройку с диагностикой</button>}
      <a href="/account/?section=progress">Посмотреть прогресс и выбрать тему</a>
    </>}
    {diagnostic && !user.onboarding_complete && ((!cycle && empty) || done) &&
      <a href="/account/">Начать без диагностики в настройках класса</a>}
    <div className="guided-controls">
      {back && !busy && <a className="identity-secondary" href={back.url}>{back.reason==='ORIGIN'?'Вернуться к теме':
        back.reason==='PUBLISHED_PARENT'?'К разделу':'К материалам'}</a>}
      {!back && <a className="identity-secondary" href="/materials">К материалам</a>}
      <a href="/account/">В кабинет</a>
    </div>
  </section>;
}
