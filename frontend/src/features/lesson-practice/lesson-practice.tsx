import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react';
import { parseJson } from '../../shared/api/json-boundary';
import { isPublicExercise, type PublicExercise, type PilotStatus } from '../../shared/exercise/dispatcher';
import { Button } from '../../shared/ui/components';
import { IdentityIcon } from '../identity/identity-icon';
import { safeReturn, useSession } from '../identity/session';
import { exerciseForm } from './exercise-contract';
import { PracticeEditor } from './practice-editor';
import { PracticeCheckmark, PracticeFlowEditor, renderPracticeMath } from './practice-flow-editor';
import './practice-flow.css';

export const practiceSection = { id: 'practice', title: 'Практика' };
const pilots = new Set([
  'polozhitelnye-i-otriczatelnye-chisla-opredelenie-koordinatnoj-pryamoj',
  'algebraicheskaya-summa-raczionalnyh-chisel-s-raznymi-znakami',
  'umnozhenie-i-delenie-raczionalnyh-chisel',
  'uproshhenie-vyrazhenij-raskrytie-skobok',
  'reshenie-linejnyh-uravnenij',
]);
const anchorPattern = /^#practice-exercise-([\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12})$/i;
// The first bank read also verifies the active Content release on a cold API.
const stagedTopics = new Set([
  'polozhitelnye-i-otriczatelnye-chisla-opredelenie-koordinatnoj-pryamoj',
  'reshenie-linejnyh-uravnenij',
]);

export function isPracticeTopic(slug: string) {
  return pilots.has(slug);
}

function exerciseAnchor(id: string) {
  return 'practice-exercise-' + id;
}

function selectedFromLocation() {
  return window.location.hash.match(anchorPattern)?.[1]?.toLowerCase() ?? null;
}

function loginHref(path: string, selected: string | null) {
  const target = safeReturn(path + '#' + (selected ? exerciseAnchor(selected) : practiceSection.id));
  return '/auth?' + new URLSearchParams({ mode: 'login', return: target });
}

export function LessonPractice({ slug, path }: { slug: string; path: string }) {
  const { user, status, refresh } = useSession();
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    const readHash = () => setSelected(selectedFromLocation());
    readHash();
    window.addEventListener('hashchange', readHash);
    return () => window.removeEventListener('hashchange', readHash);
  }, []);

  function choose(id: string | null) {
    history.replaceState(history.state, '', '#' + (id ? exerciseAnchor(id) : practiceSection.id));
    setSelected(id);
  }

  return <section className="lesson-section practice-section" id={practiceSection.id} tabIndex={-1} aria-labelledby="practice-title">
    <h2 id="practice-title">{practiceSection.title}</h2>
    {status === 'checking' && <p role="status">Проверяем вход…</p>}
    {status === 'error' && <div className="practice-recovery">
      <p role="status">Не удалось проверить вход.</p>
      <Button onClick={() => void refresh()}>Попробовать снова</Button>
    </div>}
    {status === 'ready' && !user && <div className="practice-gate worked-example">
      <div className="practice-gate-preview" aria-hidden="true" inert>
        <span/><span/><span/><span/>
      </div>
      <div className="practice-gate-copy">
        <IdentityIcon name="lock"/>
        <p>Задания с помощником доступны только авторизованным пользователям</p>
        <a className="practice-primary" href={loginHref(path, selected)}>Войти</a>
      </div>
    </div>}
    {status === 'ready' && user && <ExerciseList key={slug + ':' + user.id} owner={String(user.id)} slug={slug}
      selected={selected} choose={choose} onSessionChange={() => void refresh()} path={path}/>}
    {status === 'ready' && !user && <ExerciseList key={slug + ':guest'} owner={null} slug={slug}
      selected={selected} choose={choose} onSessionChange={() => void refresh()} path={path}/>}
  </section>;
}

type LoadState =
  | { state: 'loading' | 'error' | 'unsupported' | 'unauthorized' }
  | { state: 'ready'; exercises: PublicExercise[] };

async function readBank(slug: string, signal: AbortSignal, owner: string | null): Promise<LoadState> {
  const exercises: PublicExercise[] = [];
  const seen = new Set<string>();
  let cursor: string | null = null;
  try {
    do {
      const params = new URLSearchParams({ page_size: '20' });
      if (cursor) params.set('cursor', cursor);
      const response = await fetch('/api/v1/topics/' + encodeURIComponent(slug) + '/exercises/?' + params, {
        credentials: 'same-origin', cache: 'no-store', redirect: 'error',
        headers: { Accept: 'application/json', ...(owner && stagedTopics.has(slug) ? { 'X-Practice-Owner': owner } : {}) },
        signal: AbortSignal.any([signal, AbortSignal.timeout(stagedTopics.has(slug) ? 180_000 : 60_000)]),
      });
      if (response.status === 401) return { state: 'unauthorized' };
      if (!response.ok || !/^application\/json(?:\s*;.*)?$/i.test(response.headers.get('Content-Type') ?? '')) return { state: 'error' };
      const bytes = await response.arrayBuffer();
      if (bytes.byteLength > 1_048_576) return { state: 'error' };
      const payload = parseJson(new TextDecoder('utf-8', { fatal: true }).decode(bytes)) as {
        data?: unknown; meta?: { version?: unknown; pagination?: { next_cursor?: unknown } };
      } | null;
      if (payload?.meta?.version !== 'http-v1' || !Array.isArray(payload.data)) return { state: 'error' };
      for (const exercise of payload.data) {
        if (!isPublicExercise(exercise) || exercise.topic.slug !== slug || exercise.exercise_version.status !== 'PUBLISHED') {
          return { state: 'unsupported' };
        }
        exercises.push(exercise);
      }
      const next = payload.meta.pagination?.next_cursor;
      if (next !== null && (typeof next !== 'string' || next.length < 1 || next.length > 1024 || seen.has(next))) return { state: 'error' };
      cursor = next;
      if (cursor) seen.add(cursor);
    } while (cursor);
    return { state: 'ready', exercises };
  } catch {
    return { state: 'error' };
  }
}

function PracticeFlowCardBody({ exercise, id, owner, open, onToggle, onSessionChange }: {
  exercise: PublicExercise; id: string; owner: string; open: boolean;
  onToggle: () => void; onSessionChange: () => void;
}) {
  const [completed, setCompleted] = useState<PilotStatus | null>(exercise.pilot_status ?? null);
  const completionRequest = useRef<AbortController | null>(null);
  const staged = exercise.version === 4;
  const versionId = exercise.exercise_version.id;
  const completionId = id + '-completion';

  function sessionChanged() {
    completionRequest.current?.abort();
    setCompleted(null);
    onSessionChange();
  }
  const acceptStatus = useCallback((value: PilotStatus) => {
    completionRequest.current?.abort();
    setCompleted(value);
  }, []);
  const refreshSession = useEffectEvent(sessionChanged);

  useEffect(() => {
    if (!staged) return;
    async function readCompletion() {
      completionRequest.current?.abort();
      const controller = new AbortController();
      completionRequest.current = controller;
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(25_000)]);
      setCompleted(null);
      try {
        const response = await fetch('/api/v1/practice/' + encodeURIComponent(versionId) + '/submitted/completion/', {
          credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal,
          headers: { Accept: 'application/json', 'X-Practice-Owner': owner },
        });
        if (signal.aborted) return;
        if (response.status === 401 || response.status === 403) {
          refreshSession();
          return;
        }
        if (!response.ok) return;
        const payload = await response.json();
        if (!signal.aborted && payload?.meta?.version === 'http-v1' && typeof payload?.data?.completed === 'boolean') {
          if (typeof payload.data.completed_after_reveal === 'boolean') {
            setCompleted(payload.data.completed ? (payload.data.completed_after_reveal ? 'assisted' : 'independent')
              : payload.data.started ? 'started' : 'new');
          }
        }
      } catch {
        // There is no confirmed status to show from this read.
      }
    }
    let mounted = true;
    if (exercise.pilot_status === undefined) queueMicrotask(() => { if (mounted) void readCompletion(); });
    window.addEventListener('focus', readCompletion);
    return () => {
      mounted = false;
      window.removeEventListener('focus', readCompletion);
      completionRequest.current?.abort();
    };
  }, [staged, versionId, owner, exercise.pilot_status]);

  const done = completed === 'independent' || completed === 'assisted';
  const showCompletion = staged && !open && done;
  let label = exercise.code === 'g6_line_01' ? 'Ввести ответ' : 'Ввести ответ и решение';
  if (staged && done) label = open ? 'Свернуть результат' : 'Посмотреть результат';
  else if (staged && completed === 'started') label = open ? 'Свернуть' : 'Продолжить';
  const toggle = <button className="lesson-answer-toggle" type="button" aria-expanded={open}
    aria-controls={id + '-editor'} aria-describedby={showCompletion ? completionId : undefined}
    onClick={event => {
      event.currentTarget.focus({preventScroll: true});
      onToggle();
    }}>
    {label}
  </button>;

  return <>
    {staged ? <div className="practice-flow-entry">
      <span className="practice-flow-completion" data-assisted={showCompletion && completed === 'assisted' ? '' : undefined}
        id={completionId} role="status">
        {showCompletion && <><PracticeCheckmark/>{completed === 'assisted' ? 'Выполнено с подсказкой' : 'Выполнено'}</>}
      </span>
      {toggle}
    </div> : toggle}
    <div id={id + '-editor'} className="practice-flow-body lesson-reveal-expander" aria-hidden={!open} inert={!open}>
      <div className="lesson-reveal-clip">
        <PracticeFlowEditor exercise={exercise} owner={owner} open={open}
          onCompletion={staged ? acceptStatus : undefined} onSessionChange={sessionChanged}/>
      </div>
    </div>
  </>;
}

function ExerciseList({ owner, slug, selected, choose, path, onSessionChange }: {
  owner: string | null; slug: string; selected: string | null; choose: (id: string | null) => void;
  path: string; onSessionChange: () => void;
}) {
  const login = loginHref(path, selected);
  const [result, setResult] = useState<LoadState>({ state: 'loading' });
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(async () => {
      if (controller.signal.aborted) return;
      const value = await readBank(slug, controller.signal, owner);
      if (!controller.signal.aborted) setResult(value);
    });
    return () => controller.abort();
  }, [slug, owner, retry]);

  useEffect(() => {
    if (result.state !== 'ready') return;
    if (!selected || (!owner && !result.exercises.some(exercise => exercise.id === selected))) return;
    const card = document.getElementById(exerciseAnchor(selected)) ?? document.getElementById(practiceSection.id);
    const focused = document.activeElement;
    if (focused?.classList.contains('lesson-answer-toggle') && card?.contains(focused)) return;
    card?.focus({ preventScroll: true });
    card?.scrollIntoView({ block: 'start' });
  }, [result, owner, selected]);

  if (result.state === 'loading') return <p role="status">Загружаем задания…</p>;
  if (result.state === 'unauthorized') return <div className="practice-recovery">
    <p role="status">Войдите, чтобы открыть практику.</p><a className="practice-primary" href={login}>Войти</a>
  </div>;
  if (result.state === 'unsupported') return <p role="status">Эта версия заданий пока недоступна на странице урока.</p>;
  if (result.state !== 'ready') return <div className="practice-recovery">
    <p role="status">Не удалось загрузить задания.</p>
    <Button onClick={() => { setResult({ state: 'loading' }); setRetry(value => value + 1); }}>Попробовать снова</Button>
  </div>;
  const visible = owner ? [...result.exercises].sort((a, b) =>
    Number(b.practice_policy === 'two-errors-v1') - Number(a.practice_policy === 'two-errors-v1'))
    : result.exercises.filter(exercise => exercise.interaction_mode === 'SELF_CHECK');
  if (!visible.length) return owner ? <p>В этом уроке пока нет заданий.</p> : null;

  return <div className="practice-exercises">
    {owner && selected && !visible.some(exercise => exercise.id === selected) && <p role="status">Выбранное задание больше недоступно.</p>}
    {visible.map(exercise => {
      const form = exerciseForm(exercise);
      const id = exerciseAnchor(exercise.id);
      const open = selected === exercise.id;
      const pilot = exercise.practice_policy === 'two-errors-v1';
      const flow = exercise.practice_flow === 'answer-first-v2' && (exercise.version === 3 || exercise.version === 4)
        && (exercise.code === 'g6_line_01' || exercise.code === 'g6_linear_paren_01');
      const pilotAction = exercise.code === 'g6_line_01' ? 'Ввести координату'
        : exercise.code === 'g6_balance_01' ? 'Ввести уравнение' : 'Записать решение';
      return <article className={'worked-example practice-exercise' + (flow ? ' practice-flow-card lesson-reveal' : '')}
        data-practice-retry={flow && exercise.version === 4 ? '' : undefined}
        id={id} key={exercise.exercise_version.id}
        aria-labelledby={id + '-statement'} tabIndex={-1} data-pilot={pilot || undefined}
        data-open={flow ? open : undefined}>
        <h3 id={id + '-statement'}>{flow && exercise.version === 4 ? renderPracticeMath(exercise.statement) : exercise.statement}</h3>
        {!owner ? <p>Самопроверка. Для показа ответа из банка <a href={loginHref(path, exercise.id)}>войдите</a>.</p>
          : !form ? <p>Такая форма решения пока недоступна.</p> : flow ?
            <PracticeFlowCardBody exercise={exercise} id={id} owner={owner} open={open}
              onToggle={() => choose(open ? null : exercise.id)} onSessionChange={onSessionChange}/>
          : <>
            <Button className="practice-toggle" aria-expanded={open} aria-controls={id + '-editor'} onClick={() => choose(open ? null : exercise.id)}>
              {open ? 'Свернуть' : pilot ? pilotAction : form.mode === 'self-check' ? 'Самопроверка' : form.mode === 'final-answer' ? 'Ввести ответ'
                : form.mode === 'structured-solution' ? 'Заполнить решение' : 'Записать шаги'}
            </Button>
            <div id={id + '-editor'} hidden={!open}>
              {open && <PracticeEditor form={form} exercise={exercise} owner={owner} login={login} onSessionChange={onSessionChange}/>}
            </div>
          </>}
      </article>;
    })}
  </div>;
}
