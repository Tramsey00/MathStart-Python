import {useState} from 'react';
import {AccountDisclosure} from '../identity/account-disclosure';
import {CompactMaterialsAction} from '../public-pages/home-materials-link';
import {renderPracticeMath} from './practice-flow-editor';
import {grades, labels, OfferButton, percent, TrainingAction, type AdaptiveState, type TrainingRecord} from './adaptive-api';
import './training-directory.css';

const date=new Intl.DateTimeFormat('ru-RU',{dateStyle:'long',timeStyle:'short',timeZone:'Europe/Moscow'});
const points=new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2});

function RecordDetails({record}:{record:TrainingRecord}) {
  return <AccountDisclosure label="Подробности" className="attempt-disclosure">
    <ol className="training-details">
      {record.details.map((item,index)=><li key={index}>
        <div className="account-attempt-statement">{renderPracticeMath(item.statement,true)}</div>
        {item.answer!==null && <p>Ваш ответ — {renderPracticeMath(item.answer)}</p>}
        <strong>{item.result==='revealed' && item.correct ? 'Верно после раскрытия'
          : item.result ? labels[item.result] : 'Без ответа'}</strong>
      </li>)}
    </ol>
  </AccountDisclosure>;
}

export function TrainingDirectory({state}:{state:AdaptiveState}) {
  const [grade,setGrade]=useState(0);
  const {data,busy}=state;
  if (!data) return state.message ? null : <p role="status">Загружаем тренировки…</p>;
  const active=data.run && !data.run.end ? data.run : null;
  const matches=(item:{grade:number})=>!grade || grade===item.grade;
  const recommended=data.offers.filter(o=>matches(o) && (o.resume || o.recommended));
  const history=data.completed?.filter(matches) ?? [];
  const hiddenActive=active?.name && !data.offers.some(o=>o.resume);
  const filteredActive=active?.name && data.offers.some(o=>o.resume && !matches(o));
  return <div className="training-directory account-history">
    <div className="training-filters" role="group" aria-label="Фильтр по классу">
      {[0,...grades].map(g=><button type="button" key={g} aria-pressed={grade===g}
        onClick={()=>setGrade(g)}>{g ? g+' класс' : 'Все классы'}</button>)}
    </div>
    {active && !active.name && <p>Сначала <a href="/account/#adaptive">завершите диагностику</a>, чтобы начать тренировку.</p>}
    {filteredActive && <p>Тренировка уже начата в другом классе. <button type="button" className="training-back"
      onClick={()=>setGrade(0)}>Показать все классы</button></p>}
    {hiddenActive && <div className="training-row"><span>Начата тренировка «{active?.name}»</span>
      <TrainingAction onClick={()=>state.setPlaying(true)}>Продолжить</TrainingAction></div>}
    <section>
      <h3>Рекомендуемые тренировки</h3>
      {recommended.length ? <ul className="account-attempt-list">
        {recommended.map(o=><li className="training-row" key={o.grade+'-'+o.skill}>
          <div>
            <small>{o.grade} класс · {o.subject}{o.resume && ' · В процессе'}</small>
            <h4>{o.name}</h4>
            <p>Владение — <strong>{points.format(o.mastery!)}%</strong> · {o.count} задания</p>
          </div>
          <OfferButton mode="start" state={state} offer={o}/>
        </li>)}
      </ul> : <div className="training-empty">
        <p>Здесь появятся навыки, по которым вы прошли все задания и ещё не набрали 100%.</p>
        <a href="/account/?section=progress"><CompactMaterialsAction>К карте навыков</CompactMaterialsAction></a>
      </div>}
    </section>
    <section>
      <h3>Пройденные тренировки</h3>
      {history.length ? <ol className="account-attempt-list">
        {history.map(r=>{
          const offer=data.offers.find(o=>o.grade===r.grade && o.skill===r.skill);
          return <li className="training-entry" key={r.id}>
            <div className="training-row">
              <div>
                <small>{r.grade} класс{r.at && <> · <time dateTime={r.at}>{date.format(new Date(r.at))}</time></>}</small>
                <h4>{r.name}</h4>
                <p>Верных ответов — {r.correct} из {r.details.length}{r.score && <> · <strong>{percent(r.score)}</strong></>}</p>
                <p className="training-status" data-passed={r.mastered}>
                  {r.score && (r.score.passed?'Зачёт · ':'Без зачёта · ')}
                  {r.mastered?'Навык освоен на 100%':'Можно ещё потренироваться'}
                </p>
              </div>
              {offer && <OfferButton mode="repeat" state={state} offer={offer}/>}
            </div>
            <RecordDetails record={r}/>
          </li>;
        })}
      </ol> : <p className="training-empty">Завершите тренировку, чтобы увидеть здесь результат и свои ответы.</p>}
    </section>
    {busy && <span className="sr-only" role="status">Обновляем тренировки…</span>}
  </div>;
}
