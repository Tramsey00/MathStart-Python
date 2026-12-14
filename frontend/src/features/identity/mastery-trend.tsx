import {useState, type PointerEvent} from 'react';
import type {AccountProgressSummary} from '../../shared/api/progress-client';

const number = new Intl.NumberFormat('ru-RU', {maximumFractionDigits:1});
const moscow = {timeZone:'Europe/Moscow'} as const;
const date = new Intl.DateTimeFormat('ru-RU', {...moscow,day:'numeric',month:'short',year:'numeric'});
const time = new Intl.DateTimeFormat('ru-RU', {...moscow,hour:'2-digit',minute:'2-digit',second:'2-digit'});
const day = new Intl.DateTimeFormat('ru-RU', {...moscow,day:'numeric',month:'short'});
const ranges = [[7,'7 дней'],[30,'30 дней'],[0,'Всё время']] as const;
const msDay = 86400000;
type Point = {at:number;value:number};

function Plot({points}: {points:Point[]}) {
  const [picked,setPicked] = useState<number|null>(null);
  const first = points[0]!;
  const last = points.at(-1)!;
  const span = last.at - first.at;
  const x = (point:Point) => 100*(point.at-first.at)/span;
  const y = (point:Point) => 100-point.value;
  const index = Math.min(picked ?? points.length-1,points.length-1);
  const active = points[index]!;
  const stamp = date.format(active.at) + ' · ' + time.format(active.at);
  const path = points.map((p,i)=>i ? `H${x(p)}V${y(p)}` : `M0 ${y(p)}`).join(' ');
  const sameDay = date.format(first.at)===date.format(last.at);
  const axis = sameDay ? time : span > 300*msDay ? date : day;
  const delta = Math.round((last.value-first.value)*10)/10;
  const label = (p:Point) => number.format(p.value);

  function select(e:PointerEvent<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const at = first.at + span * (e.clientX-rect.left)/rect.width;
    let nearest = 0;
    for (let i=1;i<points.length;i++) {
      if (Math.abs(points[i]!.at-at) < Math.abs(points[nearest]!.at-at)) nearest=i;
    }
    setPicked(nearest);
  }

  return <>
    <div className="trend-caption">
      <span>{sameDay ? date.format(first.at) : date.format(first.at)+' — '+date.format(last.at)}</span>
      <span>Изменение <b data-up={delta>0}>{delta>0 ? '+' : ''}{number.format(delta)}</b></span>
    </div>
    <div className="trend-plot" role="slider" tabIndex={0} aria-label="Владение по датам, московское время"
      aria-valuemin={1} aria-valuemax={points.length} aria-valuenow={index+1}
      aria-valuetext={stamp+', '+label(active)+' из 100'}
      onPointerDown={select} onPointerMove={select}
      onPointerLeave={e=>{if(e.pointerType==='mouse')setPicked(null)}}
      onBlur={()=>setPicked(null)}
      onKeyDown={e=>{
        const target:Record<string,number> = {ArrowLeft:index-1,ArrowDown:index-1,ArrowRight:index+1,
          ArrowUp:index+1,Home:0,End:points.length-1};
        const next = target[e.key];
        if(next!==undefined){e.preventDefault();setPicked(Math.max(0,Math.min(points.length-1,next)))}
      }}>
      {[100,75,50,25,0].map(mark=><div key={mark} aria-hidden="true" className="trend-grid"
        style={{top:(100-mark)+'%'}}><span>{mark}</span></div>)}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <path d={path} fill="none" vectorEffect="non-scaling-stroke" stroke="currentColor"
          strokeLinejoin="round" strokeWidth="2.5"/>
      </svg>
      {points.map((p,i)=>(points.length<=14 || i===points.length-1) && i!==index &&
        <span key={p.at} className="trend-mark" style={{left:x(p)+'%',top:y(p)+'%'}}/>)}
      <span className="trend-cursor" style={{left:x(active)+'%'}}/>
      <span className="trend-dot" style={{left:x(active)+'%',top:y(active)+'%'}}/>
      <div className="trend-tooltip" aria-hidden="true" style={{left:x(active)+'%',transform:`translateX(-${x(active)}%)`}}>
        {stamp} <b>{label(active)}</b>
      </div>
      <div className="trend-axis" aria-hidden="true">
        <span>{axis.format(first.at)}</span>
        {span>2*msDay && <span>{axis.format(first.at+span/2)}</span>}
        <span>{axis.format(last.at)}</span>
      </div>
    </div>
    <div className="trend-caption"><span>В начале <b>{label(first)}</b></span><span>Сейчас <b>{label(last)} из 100</b></span></div>
  </>;
}

export function MasteryTrend({trend,today}:{trend:AccountProgressSummary['trend'];today:string}) {
  const [days,setDays] = useState<number>(0);
  const history:Point[] = [];
  for (const point of trend ?? []) {
    // Merge simultaneous changes at the precision displayed by the tooltip.
    const at = Math.floor(Date.parse(point.at)/1000)*1000;
    if(history.at(-1)?.at===at)history.pop();
    history.push({at,value:point.value});
  }
  const midnight = Date.parse(today+'T00:00:00+03:00');
  const start = days ? midnight-(days-1)*msDay : -Infinity;
  const points = history.filter(p=>p.at>=start);
  const before = history[history.length-points.length-1];
  if(before && points[0]?.at!==start)points.unshift({at:start,value:before.value});
  const first = points[0];
  const periods = ranges.filter(([n])=>n===0 || history[0] && history[0].at<midnight-(n-1)*msDay);
  return <section className="grade-trend">
    <div className="grade-heading"><h3>Динамика знаний</h3>
      {history.length>1 && periods.length>1 && <div role="group" aria-label="Период графика" className="trend-ranges">
        {periods.map(([n,text])=><button type="button" key={n} aria-pressed={days===n}
          onClick={()=>setDays(n)}>{text}</button>)}
      </div>}
    </div>
    <div className="trend-body">
      {trend===undefined ? <p role="status">Загружаем динамику…</p> :
        trend===null ? <p role="status">Не удалось восстановить динамику знаний.</p> :
        !first ? <p>После самооценки или первой проверки здесь появится начальная оценка владения.</p> :
        points.length===1 ? <p>{before ? 'За период без изменений' : date.format(first.at)+' · '+time.format(first.at)}
          {' · '}<b>{number.format(first.value)} из 100</b>{!before && '. Линия появится, когда оценка изменится.'}</p> :
        <Plot points={points} key={days}/>}
      {first && <small>Оценки за прошлые даты пересчитаны по текущим заданиям и правилам. Время московское.</small>}
    </div>
  </section>;
}
