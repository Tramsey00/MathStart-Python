import {useSession} from '../identity/session';
import {PracticeWorkspace} from './practice-workspace';
import {useAdaptive, grades, labels, ends, type Run} from './adaptive-api';

function Report({run}:{run:Run}) {
  const grade = run.grade;
  return <section className="adaptive-report">
    <h3>{grade ? `Рекомендуем начать с ${grade} класса` : 'Результаты диагностики'}</h3>
    {grade ? <><p>В заданиях за {grade} класс было как минимум две самостоятельные ошибки.
      Начните с отмеченных тем. Класс в профиле останется прежним.</p>
      <a className="identity-button" href={`/materials?grade=${grade}-klass`}>Открыть {grade} класс</a></>
    : <p>{run.end==='ABANDONED' ? ends.ABANDONED : run.end==='NO_CANDIDATE' ? ends.NO_CANDIDATE :
      'Чтобы предложить класс, нужны самостоятельные ответы за все шесть классов и две ошибки в одном из них'}. Выберите класс сами.</p>}
    <p>Здесь показаны только задания этой диагностики. Они не охватывают всю программу.</p>
    {grades.map(g=>{
      const items=run.items.filter(i=>i.grade===g);
      return <div key={g} className="adaptive-grade">
        <a href={`/materials?grade=${g}-klass`}>{g} класс</a>
        <div>{!items.some(i=>i.result==='correct'||i.result==='wrong') && <small>Недостаточно данных</small>}
          {items.map((i,n)=><p key={n}>{i.url ? <a href={i.url}>{i.title}</a> : i.title}
            <small>{i.result ? labels[i.result] : 'Без ответа'}</small></p>)}</div>
      </div>;
    })}
    <div className="account-learning-actions"><a className="identity-secondary" href="/materials">Все материалы</a>
      <a href="/account/">В кабинет</a></div>
  </section>;
}

export function Adaptive({owner}:{owner:string}) {
  const {data,busy,message,send}=useAdaptive(owner);
  const {sessionChanged}=useSession();
  const run=data?.run;
  const item=run?.items.at(-1);
  const active=run && !run.end;
  const report=run?.end && !run.name && run.end!=='ABANDONED' ? run : data?.diagnostic;
  return <section className="adaptive" id="adaptive">
    <h2>{run?.name ? 'Тренировка · '+run.name : 'Диагностика знаний · 5–10 классы'}</h2>
    {message && <p role="status">{message}</p>}
    {active ? <>
      <p aria-live="polite">Задание {run.items.length} · {item?.grade} класс · {item?.title}</p>
      <p>{run.name ? 'Закрепляем основу навыка. В тренировке 2–3 задания.' : 'До 10 заданий. В результат попадёт первый проверенный ответ.'}</p>
      {run.exercise ? <PracticeWorkspace key={run.exercise.exercise_version.id} exercises={[run.exercise]}
        owner={owner} selected={run.exercise.id} choose={()=>{}} highlightEquation={false} onSessionChange={sessionChanged} guided/>
        : <p>Задание больше недоступно. Перейдите к следующему.</p>}
      <div className="account-learning-actions">
        <button className="identity-button" disabled={busy} onClick={()=>void send('next')}>Далее</button>
        <button className="identity-secondary" disabled={busy} onClick={()=>void send('skip')}>Пропустить</button>
        <button className="identity-secondary" disabled={busy} onClick={()=>void send('abandon')}>Завершить досрочно</button>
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
