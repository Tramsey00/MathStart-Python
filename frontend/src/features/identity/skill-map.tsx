import {useSession} from './session';
import {OfferButton,useAdaptive} from '../lesson-practice/adaptive-api';
import {AccountDisclosure} from './account-disclosure';
import {Select} from '@base-ui/react/select';
import {useState} from 'react';
import type {GradeSkill, PracticeLink} from '../../shared/api/progress-client';
import {skillLabel} from './skill-labels';

const score = new Intl.NumberFormat('ru-RU', {maximumFractionDigits:2});
const outcome:Record<PracticeLink['result'],string> = {
  open:'Нет проверки', wrong:'Пока неверно', independent:'Самостоятельно', hinted:'С подсказкой',
  revealed:'После раскрытия', unverified:'Без подтверждения самостоятельности',
};
const status: Record<GradeSkill['status'], string> = {
  NOT_STARTED:'Не начат', LEARNING:'В процессе', WEAK:'Стоит повторить', MASTERED:'Освоен',
};

const marks:Record<PracticeLink['result'],string> = {
  open:'M5 12a7 7 0 1 0 14 0 7 7 0 1 0-14 0',
  wrong:'M4 10a8 8 0 1 1 1 6M4 5v5h5',
  independent:'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0m5 0 3 3 5-6',
  hinted:'M9 17c0-4-4-4-4-9a7 7 0 0 1 14 0c0 5-4 5-4 9H9Zm1 4h4',
  revealed:'M2 12Q12 -3 22 12Q12 27 2 12Zm7 0a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
  unverified:'M5 12l5 5 9-10',
};

function Mark({path}: {path:string}) {
  return <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path}/></svg>;
}

function Topics({links}: {links:PracticeLink[]}) {
  const topics = new Map<string,PracticeLink[]>();
  for (const link of links) {
    const url = link.url.slice(0, link.url.indexOf('#'));
    if (!topics.has(url)) topics.set(url, []);
    topics.get(url)!.push(link);
  }
  return <>{[...topics].map(([url,tasks]) => <div className="skill-topic" key={url}>
    <a className="skill-lesson" href={url}>{tasks[0]!.title}<Mark path="M6 18 18 6M7 6h11v11"/></a>
    {tasks.map((task,i) => <a className="skill-task" href={task.url} key={task.url} data-result={task.result}>
      <Mark path={marks[task.result]}/>
      <span>{tasks.length === 1 ? 'К заданию' : `Задание ${i+1}`}{task.done && <span className="sr-only"> пройдено</span>}</span>
      <small>{outcome[task.result]}
        {!task.done && task.help === 'hint' && ' · Получена подсказка'}
        {!task.done && task.help === 'reveal' && ' · Решение раскрыто'}
        {task.result === 'wrong' && task.help === 'none' && ' · Можно попробовать снова'}
        {(!task.done && task.help !== 'none' || task.result === 'hinted' || task.result === 'revealed') && ' · Для полного зачёта нужен новый вариант'}
      </small>
      <span>{task.result !== 'open' && <><span className="sr-only">Вклад в навык </span>{score.format(task.points)} / 100</>}</span>
      <Mark path="m9 5 7 7-7 7"/>
    </a>)}
  </div>)}</>;
}

type MapProps = {
  skills:GradeSkill[];
  averages:{name:string;average_mastery:number}[];
  report:(code:string)=>Promise<void>;
  message:string;
  pending:string|null;
};

const sortItems = [
  {value:'default', label:'По предметам'},
  {value:'high', label:'Сначала сильные'},
  {value:'low', label:'Сначала низкие оценки'},
  {value:'review', label:'Сначала на повторение'},
];

export function SkillMap({skills, averages, report, message, pending}:MapProps) {
  const {user}=useSession();
  const adaptive=useAdaptive(String(user?.id));
  const [subject,setSubject] = useState('');
  const [order,setOrder] = useState('default');
  const subjects = new Map<string,GradeSkill[]>();
  for (const skill of skills) {
    for (const name of new Set(skill.links.map(link => link.subject))) {
      if (!subjects.has(name)) subjects.set(name, []);
      subjects.get(name)!.push(skill);
    }
  }

  return <section className="skill-map">
    <div className="grade-heading">
      <h3>Карта навыков</h3>
      <Select.Root items={sortItems} value={order} modal={false} onValueChange={value=>{if(value) setOrder(value);}}>
        <Select.Trigger className="skill-sort" aria-label="Сортировка навыков">
          <Select.Value/>
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">
            <path d="m4 7 5 5 5-5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"/>
          </svg>
        </Select.Trigger>
        <Select.Portal>
          <Select.Positioner className="skill-sort-position" align="end" alignItemWithTrigger={false} sideOffset={6} collisionPadding={10}>
            <Select.Popup className="skill-sort-popup">
              <Select.List className="skill-sort-list">
                {sortItems.map(item=><Select.Item key={item.value} value={item.value} className="skill-sort-item">
                  <Select.ItemText>{item.label}</Select.ItemText>
                  <Select.ItemIndicator>
                    <svg width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">
                      <path d="m3 9 4 4 8-8" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  </Select.ItemIndicator>
                </Select.Item>)}
              </Select.List>
            </Select.Popup>
          </Select.Positioner>
        </Select.Portal>
      </Select.Root>
    </div>
    <p>Откройте навык, чтобы выбрать задание или отметить знакомую тему. Владение показано по шкале от 0 до 100.</p>
    {subjects.size > 1 && <div role="group" aria-label="Предмет" className="skill-filters">
      {['', ...subjects.keys()].map(name => <button key={name} type="button" aria-pressed={name===subject}
        onClick={()=>setSubject(name)}>{name || 'Все предметы'}</button>)}
    </div>}
    <div role="status">{message}</div>
    {[...subjects].map(([name,group]) => {
      if (subject && subject !== name) return null;
      const tasks = new Map(group.flatMap(s=>s.links.filter(t=>t.subject===name).map(t=>[t.url,t.done] as const)));
      const done = [...tasks.values()].filter(Boolean).length;
      if (order === 'high') group.sort((a,b)=>b.mastery-a.mastery);
      if (order === 'low') group.sort((a,b)=>a.mastery-b.mastery);
      if (order === 'review') group.sort((a,b)=>Number(b.status==='WEAK')-Number(a.status==='WEAK'));
      return <section className="skill-subject" key={name}>
        <div className="grade-heading">
          <h4>{name}{averages.map(a=>a.name===name && <small key={name}>Владение · {score.format(a.average_mastery)} из 100</small>)}</h4>
          <div className="skill-coverage">
            <small>Пройдено заданий · {done} из {tasks.size}</small>
            <span aria-hidden="true" className="skill-blocks">
              {tasks.size <= 36 ? [...tasks].map(([url,complete]) =>
                <i key={url} data-complete={complete}/>) :
                <i data-complete="true" style={{flex:'0 0 ' + (100 * done / tasks.size) + '%'}}/>}
            </span>
          </div>
        </div>
        {group.map(skill=>{
          const label = skillLabel(skill.code,skill.name);
          const links = skill.links.filter(t=>t.subject===name);
          return <AccountDisclosure key={skill.code} className="skill-row" label={<>
              <span>{label}<small>{status[skill.status]}{skill.assessed && ' · Проверено на практике'}
                {skill.reported && ' · Самооценка'}</small></span>
              <span className="skill-meter">
                <span className="grade-track" aria-hidden="true"><span style={{width:skill.mastery+'%'}}/></span>
                <span><span className="sr-only">Владение из 100 </span>{score.format(skill.mastery)}</span>
              </span>
              <span className="skill-count">Задания {links.filter(t=>t.done).length}/{links.length}</span>
            </>}>
            <div className="skill-work">
              <Topics links={links}/>
              <OfferButton state={adaptive} offer={adaptive.data?.offers.find(o=>o.skill===skill.code &&
                links.some(l=>l.url.endsWith('#practice-exercise-'+o.exercise)))}/>
              {skill.available && <div className="skill-report">
                <p>Знакомы с темой? Самооценку можно поставить один раз. Она повлияет на владение навыком.</p>
                <button className="identity-secondary" type="button" disabled={pending!==null}
                  aria-label={`Отметить знакомым: ${label}`} onClick={()=>void report(skill.code)}>
                  {pending===skill.code ? 'Сохраняем…' : 'Уже знакомо'}
                </button>
              </div>}
            </div>
          </AccountDisclosure>;
        })}
      </section>;
    })}
  </section>;
}
