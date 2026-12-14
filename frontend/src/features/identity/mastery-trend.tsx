import {useState, type PointerEvent} from 'react';
import type {AccountProgressSummary, GradeSeries} from '../../shared/api/progress-client';

const number = new Intl.NumberFormat('ru-RU', {maximumFractionDigits:1});
const moscow = {timeZone:'Europe/Moscow'} as const;
const date = new Intl.DateTimeFormat('ru-RU', {...moscow,day:'numeric',month:'short',year:'numeric'});
const time = new Intl.DateTimeFormat('ru-RU', {...moscow,hour:'2-digit',minute:'2-digit',second:'2-digit'});
const day = new Intl.DateTimeFormat('ru-RU', {...moscow,day:'numeric',month:'short'});
const ranges = [[7,'7 дней'],[30,'30 дней'],[0,'Всё время']] as const;
const msDay = 86400000;
type Point = {at:number;value:number};
type Series = {grade:string;points:Point[];unavailable:boolean;previous:Point|undefined};

function samples(data:GradeSeries,start:number):Series {
  const points:Point[] = [];
  let previous:Point|undefined;
  for (const point of data.trend ?? []) {
    const at = Date.parse(point.at);
    if(at<start){previous={at,value:point.value};continue}
    if(points.at(-1)?.at===at)points.pop();
    points.push({at,value:point.value});
  }
  return {grade:data.grade,points,previous,unavailable:data.trend===null};
}

function known(s:Series,at:number) {
  // Never read a later measurement or interpolate a score between events.
  let lo=0, hi=s.points.length;
  while(lo<hi){
    const mid=(lo+hi)>>1;
    if(s.points[mid]!.at<=at)lo=mid+1;else hi=mid;
  }
  return s.points[lo-1] ?? s.previous;
}

function Plot({series,compare}:{series:Series[];compare:boolean}) {
  const [picked,setPicked] = useState<number|null>(null);
  const [hidden,setHidden] = useState<string[]>([]);
  const [focus,setFocus] = useState('');
  const visible=series.filter(s=>!hidden.includes(s.grade) && s.points.length);
  const times=[...new Set(visible.flatMap(s=>s.points.map(p=>p.at)))].sort((a,b)=>a-b);
  const first=times[0] ?? 0;
  const last=times.at(-1) ?? first;
  const span=last-first;
  const index=Math.min(picked??times.length-1,times.length-1);
  const at=times[index]??0;
  const x=(t:number)=>span ? 100*(t-first)/span : 50;
  const sameDay=date.format(first)===date.format(last);
  const axis=sameDay?time:span>300*msDay?date:day;
  const stamp=date.format(at)+' · '+time.format(at);
  const active=visible.some(s=>s.grade===focus)?focus:'';
  const lines=[...visible].sort((a,b)=>Number(a.grade===active)-Number(b.grade===active));
  const readout=visible.map(s=>{
    const point=known(s,at);
    return s.grade+' класс '+(point?number.format(point.value):'нет данных');
  }).join(', ');
  const solo=series[0]!;
  const from=solo.previous ?? solo.points[0];
  const end=solo.points.at(-1);
  const delta=from && end?Math.round((end.value-from.value)*10)/10:0;
  function select(e:PointerEvent<HTMLDivElement>){
    const rect=e.currentTarget.getBoundingClientRect();
    const target=first+span*(e.clientX-rect.left)/rect.width;
    let nearest=0;
    for(let i=1;i<times.length;i++){
      if(Math.abs(times[i]!-target)<Math.abs(times[nearest]!-target))nearest=i;
    }
    setPicked(nearest);
  }

  return <>
    {compare && <div className="trend-legend" role="group" aria-label="Показать или скрыть класс">
      {series.map(s=>{
        const off=hidden.includes(s.grade);
        const point=known(s,at);
        return <button type="button" key={s.grade} data-grade={s.grade} aria-pressed={!off}
          disabled={!s.points.length} onPointerEnter={()=>setFocus(s.grade)} onPointerLeave={()=>setFocus('')}
          onFocus={()=>setFocus(s.grade)} onBlur={()=>setFocus('')}
          onClick={()=>{setPicked(null);setHidden(off?hidden.filter(g=>g!==s.grade):[...hidden,s.grade])}}>
          <span><i/>{s.grade} класс</span>
          <b>{s.unavailable?'Недоступно':!s.points.length?s.previous?number.format(s.previous.value)+' без изменений':'Нет данных':
            off?'Скрыт':point?number.format(point.value):'—'}</b>
        </button>;
      })}
    </div>}
    {!times.length ? <p>{series.some(s=>s.points.length)?'Выберите класс в легенде, чтобы вернуть линию.':
      series.some(s=>s.unavailable)?'Не удалось восстановить динамику знаний.':
      series.some(s=>s.previous)?'За этот период оценка не менялась.' + (!compare && from?' Владение '+number.format(from.value)+' из 100.':''):
      'После самооценки или первой проверки здесь появится начальная оценка владения.'}</p> :
    <>
      <div className="trend-caption">
        <span>{sameDay?date.format(first):date.format(first)+' — '+date.format(last)}</span>
        {!compare && <span>Изменение <b data-up={delta>0}>{delta>0?'+':''}{number.format(delta)}</b></span>}
      </div>
      <div className="trend-plot" data-single={!span} role="slider" tabIndex={0} aria-label="Владение по датам, московское время"
        aria-valuemin={1} aria-valuemax={times.length} aria-valuenow={index+1} aria-valuetext={stamp+', '+readout}
        onPointerDown={select} onPointerMove={select} onPointerLeave={e=>{if(e.pointerType==='mouse')setPicked(null)}}
        onBlur={()=>setPicked(null)} onKeyDown={e=>{
          const next:Record<string,number>={ArrowLeft:index-1,ArrowDown:index-1,ArrowRight:index+1,
            ArrowUp:index+1,Home:0,End:times.length-1};
          const target=next[e.key];
          if(target!==undefined){e.preventDefault();setPicked(Math.max(0,Math.min(times.length-1,target)))}
        }}>
        {[100,75,50,25,0].map(mark=><div key={mark} aria-hidden="true" className="trend-grid"
          style={{top:(100-mark)+'%'}}><span>{mark}</span></div>)}
        {lines.map(s=><div key={s.grade} className="trend-line" data-grade={compare?s.grade:undefined}
          data-dim={!!active && s.grade!==active} aria-hidden="true">
          <svg viewBox="0 0 100 100" preserveAspectRatio="none">
            <polyline points={s.points.map(p=>x(p.at)+','+(100-p.value)).join(' ')}
              fill="none" stroke="currentColor" strokeLinejoin="round" strokeLinecap="round"
              strokeWidth={compare && active!==s.grade?2:2.6} vectorEffect="non-scaling-stroke"/>
          </svg>
          {s.points.map(p=>p.at===at || s.points.length===1 || (!compare && times.length<=12) ?
            <span key={p.at} className={p.at===at?'trend-dot':'trend-mark'}
              style={{left:x(p.at)+'%',top:(100-p.value)+'%'}}/>:null)}
        </div>)}
        <span className="trend-cursor" style={{left:x(at)+'%'}}/>
        <div className="trend-tooltip" aria-hidden="true" style={{left:x(at)+'%',transform:`translateX(-${x(at)}%)`}}>
          {stamp}{compare ? visible.map(s=>{
            const exact=known(s,at);
            return exact?.at===at && <b key={s.grade} data-grade={s.grade}>{s.grade} кл. {number.format(exact.value)}</b>;
          }):<b>{number.format(known(solo,at)!.value)}</b>}
        </div>
        {!!span && <div className="trend-axis" aria-hidden="true">
          <span>{axis.format(first)}</span>
          {span>2*msDay && <span>{axis.format(first+span/2)}</span>}
          <span>{axis.format(last)}</span>
        </div>}
      </div>
      {compare?<p>В легенде показаны последние известные оценки к выбранному моменту.</p>:
        <div className="trend-caption"><span>В начале <b>{number.format(from!.value)}</b></span>
          <span>Сейчас <b>{number.format(end!.value)} из 100</b></span></div>}
    </>}
  </>;
}

export function MasteryTrend({summary}:{summary:AccountProgressSummary}) {
  const [days,setDays]=useState<number>(0);
  const [compare,setCompare]=useState(false);
  const midnight=Date.parse(summary.activity.week.at(-1)!.date+'T00:00:00+03:00');
  const selected:GradeSeries={grade:summary.grade!,average_mastery:summary.average_mastery,trend:summary.trend??null};
  const data=compare?[selected,...(summary.other_grades??[])].sort((a,b)=>Number(a.grade)-Number(b.grade)):[selected];
  const start=days?midnight-(days-1)*msDay:-Infinity;
  return <section className="grade-trend">
    <div className="grade-heading"><h3>Динамика знаний</h3>
      <div className="trend-scope" role="group" aria-label="Классы на графике">
        <button type="button" aria-pressed={!compare} onClick={()=>setCompare(false)}>{summary.grade} класс</button>
        <button type="button" aria-pressed={compare} onClick={()=>setCompare(true)}>Все классы</button>
      </div>
    </div>
    <div className="trend-body">
      <div className="trend-ranges" role="group" aria-label="Период графика">
        {ranges.map(([n,text])=><button type="button" key={n} aria-pressed={days===n}
          onClick={()=>setDays(n)}>{text}</button>)}
      </div>
      {summary.trend===undefined?<p role="status">Загружаем динамику…</p>:
        <Plot key={String(compare)+days} compare={compare} series={data.map(s=>samples(s,start))}/>}
      <small>Оценки за прошлые даты пересчитаны по текущим заданиям и правилам.</small>
    </div>
  </section>;
}
