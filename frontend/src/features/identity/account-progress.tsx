import {useEffect, useRef, useState} from 'react';
import {Link} from 'react-router';
import {createProgressClient, type GradeActivity, type GradeSkill, type RecentPractice} from '../../shared/api/progress-client';
import {MasteryRing} from '../../shared/ui/mastery-ring';
import {SkillMap} from './skill-map';
import './grade-dashboard.css';
import {RequestScope} from '../../shared/api/request-scope';
import {useProgressSummary} from './progress-summary';
import {skillLabel} from './skill-labels';

const api = createProgressClient();
const date = new Intl.DateTimeFormat('ru-RU', {day:'numeric', month:'short', year:'numeric', hour:'2-digit', minute:'2-digit', timeZone:'Europe/Moscow'});
const number = new Intl.NumberFormat('ru-RU');
const weekday = new Intl.DateTimeFormat('ru-RU', {weekday:'short', timeZone:'UTC'});
const shortDate = new Intl.DateTimeFormat('ru-RU', {day:'numeric', month:'numeric', timeZone:'UTC'});

function resultLabel(item: RecentPractice) {
  if (item.outcome === 'WRONG') return 'Пока неверно';
  if (item.outcome !== 'CORRECT') return 'Без оценки';
  if (item.reason === 'REVEAL_EXPOSURE') return 'Верно после раскрытия';
  if (item.reason === 'HINT_EXPOSURE') return 'Верно с подсказкой';
  return item.independent ? 'Решено самостоятельно' : 'Верно, повтор';
}

function Metric({label, value, total}: {label:string; value:number; total:number}) {
  return <div className="grade-metric">
    <span>{label}</span><span><b>{value}</b> из {total}</span>
    <span className="grade-track" aria-hidden="true"><span style={{width: total ? value / total * 100 + '%' : 0}}/></span>
  </div>;
}

const outcomes = [
  ['independent', 'Самостоятельно'],
  ['hinted', 'С подсказкой'],
  ['revealed', 'После раскрытия'],
  ['repeated', 'Верные повторы'],
  ['wrong', 'Неверно'],
  ['ungraded', 'Без оценки'],
] as const;

function Activity({activity: {week, results}}: {activity:GradeActivity}) {
  const peak = Math.max(1, ...week.map(d => d.count));
  const total = Object.values(results).reduce((a,b) => a+b, 0);
  const correct = total - results.wrong - results.ungraded;
  const checks = week.reduce((n,d) => n + d.count, 0);
  return <section className="grade-activity">
    <div className="grade-heading"><h3>Практика</h3><span>Текущие задания класса</span></div>
    <div className="grade-charts">
      <section>
        <h4>Последние 7 дней</h4>
        <p>Проверок <b>{number.format(checks)}</b> · Дней с практикой <b>{week.filter(d => d.count).length}</b></p>
        <ol className="grade-week">
          {week.map(({date:day,count}) => <li key={day}>
            <div><b>{number.format(count)}</b><span style={{height: 96 * count / peak + 'px'}}/></div>
            <time dateTime={day}>{weekday.format(new Date(day))}<small>{shortDate.format(new Date(day))}</small></time>
          </li>)}
        </ol>
        <small>Даты по Москве</small>
      </section>
      <section>
        <h4>Результаты за всё время</h4>
        {total ? <>
          <p>Проверок <b>{number.format(total)}</b> · Верных ответов <b>{number.format(correct)}</b></p>
          <div className="grade-stack" aria-hidden="true">{outcomes.map(([key]) =>
            results[key] > 0 && <span key={key} data-kind={key} style={{flex:results[key]}}/>)}</div>
          <dl>{outcomes.map(([key,label]) =>
            (results[key] > 0 || key === 'independent' || key === 'wrong') &&
            <div key={key}><dt><i data-kind={key}/>{label}</dt><dd>{number.format(results[key])}</dd></div>)}</dl>
          <small>Повторы считаются отдельно. Верный ответ после раскрытия закрывает задание, но не считается самостоятельным.</small>
        </> : <p className="grade-empty">После первой проверки здесь появится результат. Вы увидите, сколько ответов дали самостоятельно и где понадобилась помощь.</p>}
      </section>
    </div>
  </section>;
}

function nextTask(skills:GradeSkill[]) {
  // Prefer a weak skill, then unfinished work in a familiar skill.
  function priority(s:GradeSkill) {
    return s.status === 'WEAK' ? 0 : s.assessed || s.reported ? 1 : 2;
  }
  for (const skill of [...skills].sort((a,b) => priority(a) - priority(b))) {
    const open = skill.links.filter(t => !t.done);
    const task = open.find(t => t.primary) ?? open[0];
    if (task) return {skill, task};
  }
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

  const next = nextTask(summary.skills);
  const assessed = summary.skills.filter(s => s.assessed).length;
  const reported = summary.skills.filter(s => s.reported).length;
  return <div className="grade-map">
    <section className="grade-overview">
      <div className="grade-snapshot">
        <div className="grade-dial">
          <MasteryRing dial value={summary.average_mastery}/>
          <div><strong>{number.format(summary.average_mastery)}</strong>из 100</div>
        </div>
        <div>
          <h3>Владение навыками · {summary.grade} класс</h3>
          <p>Это среднее по навыкам класса. Навык освоен, когда все его задания решены самостоятельно. Самооценка учитывается только для непроверенных заданий.</p>
          {reported > 0 && <small>Навыков с самооценкой · {reported}</small>}
        </div>
        <div className="grade-metrics">
          <Metric label="Пройдено заданий" value={summary.completed_count} total={summary.task_count}/>
          <Metric label="Проверено навыков" value={assessed} total={summary.active_skill_count}/>
          <Metric label="Освоено навыков" value={summary.mastered_skill_count} total={summary.active_skill_count}/>
        </div>
      </div>
      {next ? <a className="grade-next" href={next.task.url}>
        <span><small>{next.skill.status === 'WEAK' ? 'Повторить' : next.skill.reported && !next.skill.assessed ? 'Проверить себя' : assessed ? 'Продолжить практику' : 'Начать практику'} · {next.task.subject}</small>
          {skillLabel(next.skill.code, next.skill.name)}</span>
        <span>К заданию <span aria-hidden="true">→</span></span>
      </a> : <p className="grade-finished">Все задания пройдены. В карте навыков можно вернуться к любой теме.</p>}
    </section>
    {summary.activity && <Activity activity={summary.activity}/>}
    <SkillMap skills={summary.skills} averages={summary.subjects} message={message} pending={pending} report={report}/>
    <section>
      <div className="grade-heading"><h3>Последние проверки</h3><Link to="/account/?section=history">Вся история →</Link></div>
      {!summary.recent.length && <p>Здесь появятся проверки заданий этого класса.</p>}
      {summary.recent.map((item,i)=><div className="grade-result" key={item.at+i}>
        <a href={item.url}>{item.title}</a>
        <span>{resultLabel(item)}<small><time dateTime={item.at}>{date.format(new Date(item.at))} МСК</time></small></span>
      </div>)}
    </section>
  </div>;
}
