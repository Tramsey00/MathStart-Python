import { useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import type { LessonSectionData, LessonTopic } from './lesson-types';

function ContentsIcon() {
  return <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
    <path d="M8 6h12"/><path d="M8 18h12"/><path d="M8 12h12M4 6h.01M4 12h.01M4 18h.01"/>
  </svg>;
}

export type LessonBreadcrumb = { label: string; href?: string };

export function LessonHeading({ breadcrumbs, title, subtitle }: {
  breadcrumbs: readonly LessonBreadcrumb[]; title: ReactNode; subtitle?: ReactNode;
}) {
  return <header className="lesson-heading">
    <nav className="lesson-breadcrumbs" aria-label="Расположение темы"><ol>{breadcrumbs.map((item, index) => <li key={index}>
      {index > 0 && <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.4" aria-hidden="true"><path d="m6 4 4 4-4 4"/></svg>}
      {item.href ? <a href={item.href}>{item.label}</a> : <span>{item.label}</span>}
    </li>)}</ol></nav>
    <h1>{title}</h1>
    {subtitle && <p>{subtitle}</p>}
  </header>;
}

export function LessonContents({ sections, title, catalogueHref, bookmark }: { bookmark?: ReactNode; sections: readonly Pick<LessonSectionData, 'id' | 'title'>[]; title: string; catalogueHref: string }) {
  const [enhanced, setEnhanced] = useState(false);
  useEffect(() => setEnhanced(true), []);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(sections[0]?.id);
  const trigger = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const identity = useId();

  useEffect(() => {
    let frame = 0;
    const update = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const current = [...sections].reverse().find(section => {
          const element = document.getElementById(section.id);
          return element && element.getBoundingClientRect().top <= 160;
        });
        setActive(current?.id ?? sections[0]?.id);
      });
    };
    update();
    window.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, [sections]);

  useEffect(() => {
    const panel = dialog.current;
    if (!panel) return;
    if (open) {
      panel.showModal();
      panel.querySelector('button')?.focus({ preventScroll: true });
      const previous = document.body.style.overflow;
      document.body.style.overflow = 'hidden';
      return () => { document.body.style.overflow = previous; };
    }
    if (panel.open) {
      panel.close();
      trigger.current?.focus({ preventScroll: true });
    }
  }, [open]);

  return <>
    <nav className="lesson-static-contents" aria-label="Разделы урока" hidden={enhanced}><details><summary>Содержание урока</summary><ol>{sections.map(section => <li key={section.id}><a href={`#${section.id}`}>{section.title}</a></li>)}</ol></details></nav>
    <aside className="lesson-rail" aria-label="Навигация по уроку">
      <button ref={trigger} className="lesson-contents-trigger" type="button" aria-label="Содержание урока" title="Содержание урока" aria-haspopup="dialog" aria-expanded={open} aria-controls={identity} onClick={() => setOpen(true)}>
        <ContentsIcon/><span>Содержание</span>
      </button>
      {bookmark}
    </aside>
    <dialog ref={dialog} id={identity} className="lesson-contents-panel" style={{ '--lesson-contents-count': sections.length } as CSSProperties} aria-label="Содержание урока" aria-describedby={`${identity}-title`} onCancel={event => { event.preventDefault(); setOpen(false); }} onClose={event => { if (!event.currentTarget.open) setOpen(false); }} onKeyDown={event => {
      if (event.key !== 'Tab') return;
      const controls = event.currentTarget.querySelectorAll<HTMLElement>('button,a[href]');
      const first = controls[0], last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
    }} onClick={event => {
      if (event.target !== event.currentTarget) return;
      const box = event.currentTarget.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) setOpen(false);
    }}>
      <div className="lesson-panel-rail">
        <button className="lesson-panel-close" type="button" aria-label="Закрыть содержание" title="Закрыть содержание" onClick={() => setOpen(false)}>
          <ContentsIcon/><span>Содержание</span>
        </button>
      </div>
      <div className="lesson-panel-body"><div className="lesson-contents-context"><a href={catalogueHref}><svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M16 10H4m5-5-5 5 5 5"/></svg>К темам раздела</a></div>
      <h2 id={`${identity}-title`}>{title}</h2>
      <nav aria-label="Содержание урока">{sections.map((section, index) => <a key={section.id} href={`#${section.id}`} aria-current={section.id === active ? 'location' : undefined} onClick={() => {
        setActive(section.id);
        setOpen(false);
        requestAnimationFrame(() => document.getElementById(section.id)?.focus({ preventScroll: true }));
      }}><span className="lesson-contents-index" aria-hidden="true">{index + 1}.</span><span>{section.title}</span></a>)}</nav>
      </div>
    </dialog>
  </>;
}
export function LessonNote({ children }: { children: ReactNode }) { return <aside className="lesson-note">{children}</aside>; }
export function WorkedExample({ children }: { children: ReactNode }) { return <div className="worked-example">{children}</div>; }
export function SelfCheck({ question, kind, children, id }: { question: ReactNode; kind: 'answer' | 'solution'; children: ReactNode; id?: string | undefined }) {
  return <div className="self-check" id={id}><LessonDisclosure kind={kind} question={question}>{children}</LessonDisclosure></div>;
}
export function LessonDisclosure({ kind, question, children }: { kind: 'answer' | 'solution'; question?: ReactNode; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [enhanced, setEnhanced] = useState(false);
  useEffect(() => setEnhanced(true), []);
  const identity = useId();
  return <div className="lesson-reveal" data-kind={kind} data-open={open} data-enhanced={enhanced}>
    {question && <div className="lesson-question-copy">{question}</div>}
    <button className="lesson-answer-toggle" type="button" aria-controls={identity} aria-expanded={open} onClick={() => setOpen(current => !current)}>Ответ и решение</button>
    <div className="lesson-reveal-expander" id={identity} aria-hidden={enhanced && !open} inert={enhanced && !open}>
      <div className="lesson-reveal-clip"><div className="lesson-reveal-content">{children}</div></div>
    </div>
  </div>;
}
export function LessonNavigation({ previous, next, href, catalogueHref }: {
  previous: (LessonTopic & { boundary?: 'section' }) | null; next: (LessonTopic & { boundary?: 'section' }) | null; href: (topic: LessonTopic) => string; catalogueHref: string;
}) {
  const previousLabel = next && previous?.boundary === 'section' ? 'Предыдущий раздел' : 'Предыдущая тема';
  const nextLabel = previous && next?.boundary === 'section' ? 'Следующий раздел' : 'Следующая тема';
  return <nav className="lesson-navigation" aria-label="Переход между темами"><div className="lesson-page-controls">
    {previous && <a className="lesson-previous" href={href(previous)} rel="prev" aria-label={`${previousLabel}: ${previous.title}`}><span className="lesson-direction"><svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M16 10H4m5-5-5 5 5 5"/></svg>{previousLabel}</span></a>}
    <a className="lesson-back" href={catalogueHref}>
      <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <rect x="2.5" y="2.5" width="6" height="6" rx="1.5"/><rect x="11.5" y="2.5" width="6" height="6" rx="1.5"/>
        <rect x="2.5" y="11.5" width="6" height="6" rx="1.5"/><rect x="11.5" y="11.5" width="6" height="6" rx="1.5"/>
      </svg>
      Все темы раздела
    </a>
    {next && <a className="lesson-next" href={href(next)} rel="next" aria-label={`${nextLabel}: ${next.title}`}><span className="lesson-direction">{nextLabel}<svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M4 10h12m-5-5 5 5-5 5"/></svg></span></a>}
    </div></nav>;
}
