import {useEffect, useRef, useState} from 'react';
import {Link} from 'react-router';
import {createProgressClient, type GradeSkill, type RecentPractice, type SkillProgress} from '../../shared/api/progress-client';
import {RequestScope} from '../../shared/api/request-scope';
import {useProgressSummary} from './progress-summary';
import {skillLabel} from './skill-labels';

const api = createProgressClient();
const date = new Intl.DateTimeFormat('ru-RU', {day:'numeric', month:'short', hour:'2-digit', minute:'2-digit'});
const percent = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2});
const skillStatus: Record<SkillProgress['status'], string> = {
  NOT_STARTED: 'Не начат',
  LEARNING: 'В процессе',
  WEAK: 'Требует повторения',
  MASTERED: 'Освоен',
};


function resultLabel(item: RecentPractice) {
  if (item.outcome === 'WRONG') return 'Пока неверно';
  if (item.outcome !== 'CORRECT') return 'Без оценки';
  if (item.reason === 'REVEAL_EXPOSURE') return 'Верно после раскрытия';
  if (item.reason === 'HINT_EXPOSURE') return 'Верно с подсказкой';
  return item.independent ? 'Решено самостоятельно' : 'Верно, повтор';
}

function Scale({value}: {value:number}) {
  return <span className="grade-track" aria-hidden="true"><span style={{transform: `scaleX(${value / 100})`}}/></span>;
}

export function AccountProgress({gradeId}: {gradeId:string | number | null}) {
  const {summary, refresh, failed} = useProgressSummary();
  const [message, setMessage] = useState('');
  const [pending, setPending] = useState<string | null>(null);
  const [mutationScope] = useState(() => new RequestScope());
  const receiptKeys = useRef(new Map<string, string>());
  useEffect(() => () => mutationScope.dispose(), [mutationScope]);

  async function report(code: string) {
    const request = mutationScope.begin();
    const key = receiptKeys.current.get(code) ?? crypto.randomUUID();
    receiptKeys.current.set(code, key);
    setPending(code);
    setMessage('');
    const result = await api.call('create_self_report', {
      signal: request.signal, idempotencyKey: key, body: {skill_codes: [code]},
    });
    if (!request.isCurrent()) return;
    if (result.ok || result.outcome !== 'unknown') receiptKeys.current.delete(code);
    if (result.ok || result.code === 'STATE_CONFLICT') {
      setMessage(result.ok ? 'Самооценка сохранена.' : 'У навыка уже есть оценённая работа. Самооценка недоступна.');
      await refresh();
    } else {
      setMessage('Не удалось подтвердить самооценку. Попробуйте ещё раз.');
    }
    if (request.isCurrent()) setPending(null);
  }

  if (gradeId == null) return <p><Link to="/account/">Выберите класс</Link>, чтобы увидеть навыки и задания.</p>;
  if (failed) return <p role="status">Не удалось загрузить прогресс. <button className="identity-secondary" onClick={()=>void refresh()}>Повторить</button></p>;
  if (!summary) return <p role="status">Загружаем прогресс…</p>;
  if (summary.average_mastery == null) return <p>Для этого класса пока нет заданий с навыками.</p>;

  const subjects = new Map<string, GradeSkill[]>();
  for (const skill of summary.skills) {
    for (const subject of new Set(skill.links.map(link => link.subject))) {
      if (!subjects.has(subject)) subjects.set(subject, []);
      subjects.get(subject)!.push(skill);
    }
  }
  return <div className="grade-map">
    <section className="grade-overview">
      <h3>{summary.grade} класс</h3>
      <div className="grade-line"><span>Владение навыками</span>
        <strong>{percent.format(summary.average_mastery)} из 100</strong></div>
      <Scale value={summary.average_mastery}/>
      <div className="grade-totals">
        <span>Освоено навыков <b>{summary.mastered_skill_count} из {summary.active_skill_count}</b></span>
        <span>Пройдено заданий <b>{summary.completed_count} из {summary.task_count}</b></span>
      </div>
      <p>Владение — средняя оценка навыков класса. Самооценка влияет на неё, но для освоения нужны самостоятельные решения.</p>
    </section>
    <section>
      <div className="grade-line"><h3>Недавняя практика</h3><Link to="/account/?section=history">Вся история</Link></div>
      {!summary.recent.length && <p>Здесь появятся результаты проверок. Выберите тему в карте навыков.</p>}
      {summary.recent.map((item,i)=><div className="grade-line grade-result" key={item.at+i}>
        <a href={item.url}>{item.title}</a>
        <span>{resultLabel(item)}<small><time dateTime={item.at}>{date.format(new Date(item.at))}</time></small></span>
      </div>)}
    </section>
    <section>
      <h3>Карта навыков</h3>
      <p>Откройте навык, чтобы выбрать задание или отметить, что вы уже знакомы с темой.</p>
      <div role="status">{message}</div>
      {[...subjects].map(([subject,skills])=><section className="grade-subject" key={subject}>
        <h4>{subject}</h4>
        {skills.map(skill=>{
          const label = skillLabel(skill.code, skill.name);
          const links = skill.links.filter(link=>link.subject===subject);
          const topics = new Set(links.map(link=>link.title));
          return <details key={skill.code}>
            <summary>
              <span>{label}<small>{skillStatus[skill.status]}{skill.assessed ? ' · Проверено на практике' : ''}
                {skill.reported ? ' · Самооценка' : ''}</small></span>
              <span className="grade-meter"><span className="sr-only">Владение из 100</span><Scale value={skill.mastery}/>{percent.format(skill.mastery)}</span>
            </summary>
            <div className="grade-actions">
              {[...topics].map(title=>{
                const tasks = links.filter(link=>link.title===title);
                const next = tasks.find(t=>!t.done && t.primary) ?? tasks.find(t=>!t.done);
                return next ? <a key={title} href={next.url}>{title} · К заданию</a>
                  : <span key={title}>{title} · Пройдено</span>;
              })}
              {skill.available && <button className="identity-secondary" type="button" disabled={pending!==null}
                aria-label={`Отметить знакомым: ${label}`} onClick={()=>void report(skill.code)}>
                {pending===skill.code ? 'Сохраняем…' : 'Уже знакомо'}</button>}
            </div>
          </details>;
        })}
      </section>)}
    </section>
  </div>;
}
