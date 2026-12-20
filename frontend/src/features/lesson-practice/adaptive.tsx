import {useRef, useState} from 'react';
import {Dialog} from '@base-ui/react/dialog';
import {useSession} from '../identity/session';
import {PracticeWorkspace} from './practice-workspace';
import {AdaptiveRecovery, useAdaptive, grades, labels, ends, percent, type Run} from './adaptive-api';

import {AttemptHistoryRow,HistoryRow} from '../identity/account-attempt-history';
import {MaterialsButton,CompactMaterialsAction} from '../public-pages/home-materials-link';
import {TrainingDirectory} from './training-directory';
import {trainingHref} from './adaptive-api';

function Report({run}:{run:Run}) {
  const grade=run.grade;
  const counted=run.policy!=='general-v1';
  const skipped=run.items.filter(i=>i.result==='skip');
  const allSkipped=skipped.length>0 && skipped.length===run.items.length;
  const gradeSkips=counted ? skipped.filter(i=>i.grade===grade).length : 0;
  const reason=gradeSkips>=2 ? 'вы пропустили несколько заданий' : gradeSkips
    ? 'есть и неверные ответы, и пропуски' : 'вы ошиблись как минимум дважды';
  return <section className="adaptive-report">
    <h3>{grade ? `Рекомендуем начать с ${grade} класса` : 'Результаты диагностики'}</h3>
    {grade ? <><p>В заданиях за {grade} класс {reason}. Начните с этих тем.</p>
      <a href={`/materials?grade=${grade}-klass`}><CompactMaterialsAction>{`Открыть ${grade} класс`}</CompactMaterialsAction></a></>
      : <p>{allSkipped ? 'Все задания пропущены. Определить уровень знаний пока нельзя.' :
        run.end==='NO_CANDIDATE' ? ends.NO_CANDIDATE+'.' : 'Данных для рекомендации пока недостаточно.'} Выберите класс сами.</p>}
    <p>Ошибок в диагностике — {run.error_count}. {run.unassigned>0 && `Из них за оставшиеся задания — ${run.unassigned}.`}</p>
    <div className="account-history">
    {grades.map(g=>{
      const items=run.items.filter(i=>i.grade===g);
      if (!items.length) return null;
      return <section key={g} className="attempt-day">
        <h3><a href={`/materials?grade=${g}-klass`}>{g} класс</a></h3>
        <ol className="account-attempt-list">
          {items.map((item,index)=>{
            const topic=items.findIndex(i=>i.title===item.title && i.url===item.url)===index
              ? item.url ? <a href={item.url}>{item.title}</a> : item.title
              : null;
            if (item.history) return <AttemptHistoryRow key={item.history.id} item={item.history} topic={topic} showDate/>;
            const label=item.result==='skip' && counted ? 'Пропущено · ошибка'
              : item.result ? labels[item.result] : 'Без ответа';
            const tone=item.result==='wrong' || (item.result==='skip' && counted) ? 'wrong'
              : item.result==='correct' ? 'solo' : item.result==='help' ? 'hint' : 'other';
            return <HistoryRow key={index} label={label} tone={tone} topic={topic} statement={item.statement}/>;
          })}
        </ol>
      </section>;
    })}
    </div>
  </section>;
}

function TrainingResult({run}:{run:Run}) {
  const score=run.score;
  const correct=run.correct_count;
  const helped=run.items.filter(i=>i.result==='help').length;
  const revealed=run.items.filter(i=>i.result==='revealed').length;
  return <section className="training-result" aria-label="Результат тренировки">
    <p className="training-caption">Тренировка · {run.name}</p>
    {score ? <>
      <h2>{score.passed ? 'Отличная работа!' : 'Ещё немного практики — и всё получится!'}</h2>
      {score.passed && <p className="training-mastery">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="10"/><path d="m7.5 12 3 3 6-6"/>
        </svg>Навык освоен на 100%
      </p>}
      <p>Верных ответов — {correct} из {run.items.length}. Результат тренировки — <strong>{percent(score)}</strong>.</p>
      {(helped>0 || revealed>0) && <p className="training-note">
        {helped>0 && 'За верный ответ с подсказкой засчитывается ⅔ балла. '}
        {revealed>0 && 'Задания с раскрытым ответом не дают баллов.'}
      </p>}
      {!score.passed && <p>Для зачёта нужно 50%. Откройте навык на карте, чтобы повторить теорию и попробовать снова.</p>}
    </> : run.end && <h2>{ends[run.end]}</h2>}
    <a href="/account/?section=progress"><CompactMaterialsAction>К карте навыков</CompactMaterialsAction></a>
  </section>;
}

export function Adaptive({owner,dashboard=false}:{owner:string;dashboard?:boolean}) {
  const state=useAdaptive(owner,dashboard);
  const {data,busy,message,send}=state;
  const {refresh}=useSession();
  const [finishing,setFinishing]=useState(false);
  const nextButton=useRef<HTMLButtonElement>(null);
  const cancelButton=useRef<HTMLButtonElement>(null);
  const [confirmToken,setConfirmToken]=useState<string|null>(null);
  const [selection,select]=useState<{step:string; id:string}>();
  const [checking,setChecking]=useState(false);
  async function next() {
    if (busy || checking) return;
    const token=await send('next');
    if (token) {setFinishing(false); setConfirmToken(token)}
  }
  const last=data?.run;
  const run=dashboard ? (last?.name ? last : null) : last?.name ? data?.diagnostic : last;
  const blocked=!dashboard && !!last?.name && !last.end;
  const active=run && !run.end;
  const training=run?.policy==='training-v1';
  const previous=run?.previous ?? [];
  const selected=training && selection?.step===data?.token
    ? previous.find(e=>e.id===selection?.id) : undefined;
  const position=selected ? previous.indexOf(selected)+1 : run?.items.length;
  const plan=training && run.planned && run.name ? {
    size:run.planned, name:run.name, locked:checking || busy,
    previous:previous.map((_,index)=>{
      const result=run.items[index]?.result;
      if (result==='correct') return 'independent' as const;
      if (result==='help') return 'help' as const;
      if (result==='revealed') return run.answered_correctly?.[index] ? 'assisted' as const : 'revealed' as const;
      return 'wrong' as const;
    }),
  } : undefined;
  const report=run?.end && !run.name && run.end!=='ABANDONED' ? run : data?.diagnostic;
  if (!data) return <section id="adaptive" className={dashboard?'account-pane training-page':'adaptive'}>
    {message ? <AdaptiveRecovery state={state}/> : <p role="status">Загружаем занятие…</p>}
  </section>;
  if (dashboard && (!state.playing || !run)) return <section id="adaptive" className="account-pane training-page">
    {message && <p role="status">{message}</p>}
    <TrainingDirectory state={state}/>
  </section>;
  return <section className={dashboard?'adaptive training-page':'adaptive'} id="adaptive">
    {dashboard && <button className="training-back" type="button" disabled={busy || checking}
      onClick={()=>state.setPlaying(false)}>← Все тренировки</button>}
    {run?.name && run.end && <TrainingResult run={run}/>}
    {(!dashboard || active) && <h2>{dashboard ? run?.name : 'Диагностика знаний · 5–10 классы'}</h2>}
    {message && <p role="status">{message}</p>}
    {active ? <>
      <p aria-live="polite">Задание {position}{plan && ` из ${plan.size}`}</p>
      {run.exercise ? <div className="adaptive-practice practice-section" inert={busy}>
        <PracticeWorkspace key={run.exercise.exercise_version.id} exercises={[...previous,run.exercise]}
          diagnostic={(!run.name || run.policy==='training-v1') && data?.token ? {training:!!run.name,...(plan && {plan}),token:data.token,position:run.items.length,onBusy:setChecking} : undefined}
          owner={owner} selected={selected?.id ?? run.exercise.id}
          choose={id=>{if (plan && data?.token && !plan.locked) select({step:data.token,id})}} highlightEquation={run.exercise.topic.slug==='reshenie-linejnyh-uravnenij'}
          onSessionChange={()=>void refresh()} guided/>
      </div>
        : <p>Задание больше недоступно. Перейдите к следующему.</p>}
      <div className="account-learning-actions">
        <button ref={nextButton} className="materials-button" disabled={busy || checking} onClick={()=>selected ? select(undefined) : void next()}>
          {dashboard ? <CompactMaterialsAction>{selected ? 'К текущему заданию' : plan && position===plan.size ? 'Завершить тренировку' : 'Далее'}</CompactMaterialsAction> : <CompactMaterialsAction>Далее</CompactMaterialsAction>}
        </button>
        {run.name && run.policy!=='training-v1' && <button className="identity-secondary" disabled={busy} onClick={()=>void send('skip')}>Пропустить</button>}
        <button className="identity-secondary" disabled={busy || checking || (!run.name && !run.exercise)} onClick={()=>{
          if (run.name) void send('abandon');
          else {setFinishing(true); setConfirmToken(data?.token ?? null)}
        }}>Завершить досрочно</button>
      </div></> : !dashboard && <>
      {run?.end==='ABANDONED' && !run.name && <p>Диагностика прервана. {report?'Ниже — предыдущий результат.':'Вы можете выбрать класс самостоятельно.'}</p>}
      {report && <Report run={report}/>}
      {blocked ? <a className="identity-secondary" href={trainingHref}>Сначала завершите тренировку</a> :
      <MaterialsButton disabled={!data || busy} onClick={()=>void send('test')}>{report?'Пройти ещё раз':'Начать диагностику'}</MaterialsButton>}
    </>}
    <Dialog.Root open={!!active && !run?.name && !!confirmToken && confirmToken===data?.token}
      onOpenChange={open=>{if (!open) setConfirmToken(null)}}>
      <Dialog.Portal>
        <Dialog.Backdrop className="adaptive-shade"/>
        <Dialog.Popup className="adaptive-confirm" aria-modal="true" initialFocus={cancelButton} finalFocus={nextButton}>
          <Dialog.Title>{finishing?'Завершить диагностику?':'Пропустить задание?'}</Dialog.Title>
          <Dialog.Description>{finishing
            ? 'Оставшиеся задания будут засчитаны как неправильные ответы.'
            : run?.policy!=='general-v1'
            ? 'Если вы пропустите задание, оно будет засчитано как неправильный ответ в диагностике.'
            : 'Вы начали эту диагностику по прежним правилам. Пропуск не засчитается как ошибка.'}</Dialog.Description>
          <div>
            <Dialog.Close ref={cancelButton} className="identity-button">{finishing?'Продолжить диагностику':'Продолжить решение'}</Dialog.Close>
            <button type="button" className="identity-secondary" disabled={busy || checking} onClick={()=>{
              if (!confirmToken || confirmToken!==data?.token || !run?.exercise || checking) return;
              setConfirmToken(null);
              void send(finishing?'finish':'confirm_skip',run.exercise.exercise_version.id);
            }}>{finishing?'Завершить':'Пропустить'}</button>
          </div>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  </section>;
}
