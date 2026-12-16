import {useRef, useState} from 'react';
import {Dialog} from '@base-ui/react/dialog';
import {useSession} from '../identity/session';
import {PracticeWorkspace} from './practice-workspace';
import {useAdaptive, grades, labels, ends, type Run} from './adaptive-api';

function Report({run}:{run:Run}) {
  const grade = run.grade;
  const skips = run.items.filter(i=>i.result==='skip').length;
  const wrong = run.items.filter(i=>i.result==='wrong').length;
  const counted = run.policy==='general-v2';
  const allSkipped = skips>0 && skips===run.items.length;
  const gradeSkips = counted ? run.items.filter(i=>i.grade===grade && i.result==='skip').length : 0;
  const gradeWrong = run.items.filter(i=>i.grade===grade && i.result==='wrong').length;
  const reason = !gradeSkips ? 'вы ошиблись как минимум дважды' :
    gradeWrong ? 'есть и неверные ответы, и пропуски' : 'вы пропустили как минимум два задания';
  return <section className="adaptive-report">
    <h3>{grade ? `Рекомендуем начать с ${grade} класса` : 'Результаты диагностики'}</h3>
    {grade ? <><p>В заданиях за {grade} класс {reason}.
      Начните с отмеченных тем. Класс в профиле останется прежним.</p>
      <a className="identity-button" href={`/materials?grade=${grade}-klass`}>Открыть {grade} класс</a></>
    : <p>{allSkipped ? 'Все задания пропущены. Определить уровень знаний пока нельзя' : run.end==='ABANDONED' ? ends.ABANDONED : run.end==='NO_CANDIDATE' ? ends.NO_CANDIDATE :
      'Чтобы предложить класс, нужны самостоятельные ответы за все шесть классов и две ошибки в одном из них'}. Выберите класс сами.</p>}
    <p>Ошибок в диагностике — {run.error_count}. Неверных ответов — {wrong}. Пропусков — {skips}.</p>
    <p>Здесь показаны только задания этой диагностики. Они не охватывают всю программу.</p>
    {grades.map(g=>{
      const items=run.items.filter(i=>i.grade===g);
      return <div key={g} className="adaptive-grade">
        <a href={`/materials?grade=${g}-klass`}>{g} класс</a>
        <div>{!items.some(i=>i.result==='correct'||i.result==='wrong') && <small>Недостаточно данных</small>}
          {items.map((i,n)=><p key={n}>{i.url ? <a href={i.url}>{i.title}</a> : i.title}
            <small>{counted && i.result==='skip' ? 'Пропущено · засчитано как ошибка. Стоит повторить' : i.result ? labels[i.result] : 'Без ответа'}</small></p>)}</div>
      </div>;
    })}
    <div className="account-learning-actions"><a className="identity-secondary" href="/materials">Все материалы</a>
      <a href="/account/">В кабинет</a></div>
  </section>;
}

export function Adaptive({owner}:{owner:string}) {
  const {data,busy,message,send}=useAdaptive(owner);
  const {sessionChanged}=useSession();
  const nextButton=useRef<HTMLButtonElement>(null);
  const cancelButton=useRef<HTMLButtonElement>(null);
  const [confirmToken,setConfirmToken]=useState<string|null>(null);
  const [checking,setChecking]=useState(false);
  async function next() {
    if (busy || checking) return;
    const token=await send('next');
    if (token) setConfirmToken(token);
  }
  const run=data?.run;
  const item=run?.items.at(-1);
  const active=run && !run.end;
  const report=run?.end && !run.name && run.end!=='ABANDONED' ? run : data?.diagnostic;
  return <section className="adaptive" id="adaptive">
    <h2>{run?.name ? 'Тренировка · '+run.name : 'Диагностика знаний · 5–10 классы'}</h2>
    {message && <p role="status">{message}</p>}
    {active ? <>
      <p aria-live="polite">Задание {run.items.length} · {item?.grade} класс · {item?.title}</p>
      <p>{run.name ? 'Закрепляем основу навыка. В тренировке 2–3 задания.' : 'До 10 заданий. Учитываем первый проверенный ответ.'}</p>
      {run.exercise ? <div className="adaptive-practice practice-section" inert={busy}>
        <PracticeWorkspace key={run.exercise.exercise_version.id} exercises={[run.exercise]}
          diagnostic={!run.name && data?.token ? {token:data.token,position:run.items.length,onBusy:setChecking} : undefined}
          owner={owner} selected={run.exercise.id} choose={()=>{}} highlightEquation={run.exercise.topic.slug==='reshenie-linejnyh-uravnenij'}
          onSessionChange={sessionChanged} guided/>
      </div>
        : <p>Задание больше недоступно. Перейдите к следующему.</p>}
      <div className="account-learning-actions">
        <button ref={nextButton} className="identity-button" disabled={busy || checking} onClick={()=>void next()}>Далее</button>
        {run.name && <button className="identity-secondary" disabled={busy} onClick={()=>void send('skip')}>Пропустить</button>}
        <button className="identity-secondary" disabled={busy || checking} onClick={()=>void send('abandon')}>Завершить досрочно</button>
        {!run.name && <Dialog.Root open={!!confirmToken && confirmToken===data?.token}
          onOpenChange={open=>{if (!open) setConfirmToken(null)}}>
          <Dialog.Portal>
            <Dialog.Backdrop className="adaptive-shade"/>
            <Dialog.Popup className="adaptive-confirm" aria-modal="true" initialFocus={cancelButton} finalFocus={nextButton}>
              <Dialog.Title>Пропустить задание?</Dialog.Title>
              <Dialog.Description>{run.policy==='general-v2'
                ? 'Если вы пропустите задание, оно будет засчитано как неправильный ответ в диагностике.'
                : 'Вы начали эту диагностику по прежним правилам. Пропуск не засчитается как ошибка.'}</Dialog.Description>
              <div>
                <Dialog.Close ref={cancelButton} className="identity-button">Продолжить решение</Dialog.Close>
                <button type="button" className="identity-secondary" disabled={busy || checking} onClick={()=>{
                  if (!confirmToken || confirmToken!==data?.token || !run.exercise || checking) return;
                  setConfirmToken(null);
                  void send('confirm_skip',run.exercise.exercise_version.id);
                }}>Пропустить</button>
              </div>
            </Dialog.Popup>
          </Dialog.Portal>
        </Dialog.Root>}
      </div></> : <>
      {run?.name && run.end && <div><p>{ends[run.end]}</p>
        <a className="identity-secondary" href={run.back}>Вернуться к материалу</a></div>}
      {run?.end==='ABANDONED' && !run.name && <p>Диагностика прервана. {report?'Ниже — предыдущий результат.':'Вы можете выбрать класс самостоятельно.'}</p>}
      {run?.name && <h3>Диагностика знаний · 5–10 классы</h3>}
      {report && <Report run={report}/>}
      <p>До 10 заданий из разных классов помогут выбрать темы для повторения.</p>
      <button className="identity-button" disabled={!data || busy} onClick={()=>void send('test')}>{report?'Пройти ещё раз':'Начать диагностику'}</button>
    </>}
  </section>;
}
