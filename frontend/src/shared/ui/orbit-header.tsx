import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import type { AccountProgressSummary } from '../api/progress-client';
import { Link } from 'react-router';
import { AuthLink, useSession } from '../../features/identity/session';
import { useProgressSummary } from '../../features/identity/progress-summary';
import { Brand } from './brand';
import '../lesson/lesson-shell.css';
import '../../features/public-pages/orbit.css';

const masteryFormat = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 1});

function HeaderProgress({summary}:{summary:AccountProgressSummary}) {
  const [open,setOpen] = useState(false);
  const region = useRef<HTMLDivElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const panelId = useId();
  const average = summary.average_mastery;
  const mastery = average != null ? masteryFormat.format(average) : null;
  const others = summary.other_grades ?? [];
  function show(value:boolean, delay=0) {
    window.clearTimeout(timer.current);
    if (delay) timer.current=window.setTimeout(()=>setOpen(value),delay);
    else setOpen(value);
  }
  useEffect(()=>{
    function dismiss(e:PointerEvent) {
      if (!region.current?.contains(e.target as Node)) show(false);
    }
    function escape(e:KeyboardEvent) {if(e.key==='Escape')show(false)}
    document.addEventListener('pointerdown',dismiss);
    document.addEventListener('keydown',escape);
    return ()=>{
      window.clearTimeout(timer.current);
      document.removeEventListener('pointerdown',dismiss);
      document.removeEventListener('keydown',escape);
    };
  },[]);
  return <div ref={region} className="orbit-progress-region"
    onPointerEnter={e=>{if(e.pointerType==='mouse')show(true,120)}}
    onPointerLeave={e=>{if(e.pointerType==='mouse')show(false,150)}}
    onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))show(false)}}>
    <Link className="orbit-header-progress" onClick={()=>show(false)}
      onFocus={e=>{if(e.currentTarget.matches(':focus-visible'))show(true)}}
      aria-describedby={open && others.length ? panelId : undefined}
      aria-label={summary.grade ? `Прогресс ${summary.grade} класса. ${mastery == null ? 'Пока нет заданий' : 'Владение ' + mastery + ' из 100'}` : 'Выберите класс'}
      to="/account/?section=progress">
      {summary.grade ? <>
        <span className="orbit-progress-label">{summary.grade} класс
          {average != null && <span><b>{mastery}</b> / 100</span>}
        </span>
        {average == null ? 'Пока нет заданий' :
          <span className="orbit-progress-bar" aria-hidden="true"><span style={{width:average+'%'}}/></span>}
      </> : 'Выберите класс'}
    </Link>
    {others.length>0 && <>
      <button className="orbit-grades-toggle" type="button" aria-label="Прогресс других классов"
        aria-controls={panelId} aria-expanded={open} onClick={()=>show(!open)}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="m5 9 7 7 7-7"/></svg>
      </button>
      <div className="orbit-grades-flyout" id={panelId} role="tooltip" aria-hidden={!open}>
        {others.map(g=><div key={g.grade}>
          <span className="orbit-progress-label">{g.grade} класс
            <span>{g.average_mastery===null?'Нет данных':<><b>{masteryFormat.format(g.average_mastery)}</b> / 100</>}</span>
          </span>
          <span className="orbit-progress-bar" aria-hidden="true"><span style={{width:(g.average_mastery??0)+'%'}}/></span>
        </div>)}
      </div>
    </>}
  </div>;
}

export function OrbitHeader({
  contained = false, catalogueHref = '/materials', dark, onTheme, leading, actions, panel, showCatalogueLink = true,
}: {
  contained?: boolean;
  catalogueHref?: string;
  dark: boolean;
  onTheme: () => void;
  leading?: ReactNode;
  actions?: ReactNode;
  panel?: ReactNode;
  showCatalogueLink?: boolean;
}) {
  const {summary, failed, refresh} = useProgressSummary();
  const {status,user} = useSession();
  const header = <header className="lesson-header"><div className="lesson-header-inner">
    <div className="lesson-header-start">{leading}<Brand /></div>
    {!summary && (status==='checking' || user) && <div className="orbit-progress-region">
      <span className="orbit-header-progress" role="status" aria-busy={!failed}
        aria-label={failed ? 'Прогресс недоступен' : 'Загружаем данные'}>{failed && <button type="button" onClick={()=>void refresh()}>Повторить</button>}</span>
    </div>}
    {summary && <HeaderProgress key={summary.user_id+'-'+summary.grade_id} summary={summary}/>}
    <div className="lesson-header-end">
      {showCatalogueLink && <nav className="lesson-header-nav" aria-label="Основная навигация"><a href={catalogueHref}><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 6c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1Zm0 0v14"/></svg><span>Материалы</span></a></nav>}
      {actions}
      <button className="lesson-theme-toggle" type="button" aria-label={dark ? 'Включить светлую тему' : 'Включить тёмную тему'} onClick={onTheme}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true">
          <g className="lesson-theme-sun"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></g>
          <path className="lesson-theme-moon" d="M20 14a8 8 0 0 1-10-10 8.5 8.5 0 1 0 10 10Z"/>
        </svg>
      </button>
      <AuthLink/>
    </div>
  </div>{panel}</header>;
  return contained ? header : <div className="orbit-site orbit-header-only">{header}</div>;
}
