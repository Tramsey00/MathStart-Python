import {useRef, useState} from 'react';
import {Dialog} from '@base-ui/react/dialog';
import {useSession} from '../identity/session';
import {PracticeWorkspace} from './practice-workspace';
import {useAdaptive, grades, labels, ends, percent, type Run} from './adaptive-api';

import {AttemptHistoryRow,HistoryRow} from '../identity/account-attempt-history';
import {CompactMaterialsAction} from '../public-pages/home-materials-link';
import {useProgressSummary} from '../identity/progress-summary';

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

export function Adaptive({owner}:{owner:string}) {
  const {data,busy,message,send}=useAdaptive(owner);
  const {sessionChanged}=useSession();
  const {refresh}=useProgressSummary();
  const [finishing,setFinishing]=useState(false);
  const nextButton=useRef<HTMLButtonElement>(null);
  const cancelButton=useRef<HTMLButtonElement>(null);
  const [confirmToken,setConfirmToken]=useState<string|null>(null);
  const [checking,setChecking]=useState(false);
  async function next() {
    if (busy || checking) return;
    const token=await send('next');
    if (token) {setFinishing(false); setConfirmToken(token)}
    if (data?.run?.policy==='training-v1') void refresh();
  }
  const run=data?.run;
  const active=run && !run.end;
  const report=run?.end && !run.name && run.end!=='ABANDONED' ? run : data?.diagnostic;
  return <section className="adaptive" id="adaptive">
    <h2>{run?.name ? 'Тренировка · '+run.name : 'Диагностика знаний · 5–10 классы'}</h2>
    {message && <p role="status">{message}</p>}
    {active ? <>
      <p aria-live="polite">Задание {run.items.length}{run.policy==='training-v1' && ' из 3'}</p>
      {run.exercise ? <div className="adaptive-practice practice-section" inert={busy}>
        <PracticeWorkspace key={run.exercise.exercise_version.id} exercises={[run.exercise]}
          diagnostic={(!run.name || run.policy==='training-v1') && data?.token ? {training:!!run.name,token:data.token,position:run.items.length,onBusy:setChecking} : undefined}
          owner={owner} selected={run.exercise.id} choose={()=>{}} highlightEquation={run.exercise.topic.slug==='reshenie-linejnyh-uravnenij'}
          onSessionChange={sessionChanged} guided/>
      </div>
        : <p>Задание больше недоступно. Перейдите к следующему.</p>}
      <div className="account-learning-actions">
        <button ref={nextButton} className="identity-button" disabled={busy || checking} onClick={()=>void next()}>Далее</button>
        {run.name && run.policy!=='training-v1' && <button className="identity-secondary" disabled={busy} onClick={()=>void send('skip')}>Пропустить</button>}
        <button className="identity-secondary" disabled={busy || checking || (!run.name && !run.exercise)} onClick={()=>{
          if (run.name) void send('abandon');
          else {setFinishing(true); setConfirmToken(data?.token ?? null)}
        }}>Завершить досрочно</button>
      </div></> : <>
      {run?.name && run.end && <div><p>{run.score ? `Результат тренировки · ${percent(run.score)}. ${run.score.passed?'Навык освоен · 100 из 100.':'Для зачёта нужно 50%. Владение навыком сохранено.'}` : ends[run.end]}</p>
        <a className="identity-button" href="/account/?section=progress">К карте навыков</a>
        <a className="identity-secondary" href={run.back}>Вернуться к материалу</a></div>}
      {run?.end==='ABANDONED' && !run.name && <p>Диагностика прервана. {report?'Ниже — предыдущий результат.':'Вы можете выбрать класс самостоятельно.'}</p>}
      {run?.name && <h3>Диагностика знаний · 5–10 классы</h3>}
      {report && <Report run={report}/>}
      <button className="identity-button" disabled={!data || busy} onClick={()=>void send('test')}>{report?'Пройти ещё раз':'Начать диагностику'}</button>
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
