import {safeRead} from '../../shared/api/safe-read';
import { lazy, Suspense, useEffect, useState } from 'react';
import bankTopics from './bank-topics.json';
import { parseJson } from '../../shared/api/json-boundary';
import { isPublicExercise, isRetryPractice, type PublicExercise } from '../../shared/exercise/dispatcher';
import { Button } from '../../shared/ui/components';
import { CompactMaterialsAction } from '../public-pages/home-materials-link';
import { IdentityIcon } from '../identity/identity-icon';
import { safeReturn, useSession } from '../identity/session';
import { exerciseAnchor, exerciseForm } from './exercise-contract';
import { renderFractions } from './practice-fractions';
function practiceUnavailable() {
  return {default: () => <p role="alert">Не удалось загрузить практику.{' '}
    <button type="button" onClick={() => window.location.reload()}>Обновить страницу</button>
  </p>};
}

const PracticeFlowEditor = lazy(() => import('./practice-flow-editor').then(m => ({default:m.PracticeFlowEditor})).catch(practiceUnavailable));
const PracticeWorkspace = lazy(() => import('./practice-workspace').then(m => ({default:m.PracticeWorkspace})).catch(practiceUnavailable));

const PracticeEditor = lazy(() => import('./practice-editor').then(m => ({default:m.PracticeEditor})).catch(practiceUnavailable));
const equationsTopic = 'reshenie-linejnyh-uravnenij';
export const practiceSection = { id: 'practice', title: 'Практика' };
const anchorPattern = /^#practice-exercise-([\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12})$/i;
export function useLessonBank(slug: string | undefined) {
  const { user, status } = useSession();
  const owner = user ? String(user.id) : null;
  const [retry, setRetry] = useState(0);
  const [loaded, setLoaded] = useState<{ slug: string; owner: string | null; retry: number; result: LoadState }>();
  useEffect(() => {
    if (!slug || !bankTopics.includes(slug) || status !== 'ready') return;
    const controller = new AbortController();
    void readBank(slug, controller.signal, owner).then(result => {
      if (!controller.signal.aborted) setLoaded({ slug, owner, retry, result });
    });
    return () => controller.abort();
  }, [slug, owner, status, retry]);
  const result: LoadState | undefined = !slug || !bankTopics.includes(slug) ? undefined
    : status === 'error' ? { state: 'error' }
    : status === 'ready' && loaded?.slug === slug && loaded.owner === owner && loaded.retry === retry
      ? loaded.result : { state: 'loading' };
  return { result, reload: () => setRetry(value => value + 1) };
}

function selectedFromLocation() {
  return window.location.hash.match(anchorPattern)?.[1]?.toLowerCase() ?? null;
}

function loginHref(path: string, selected: string | null, sectionId: string) {
  const target = safeReturn(path + '#' + (selected ? exerciseAnchor(selected) : sectionId));
  return '/auth?' + new URLSearchParams({ mode: 'login', return: target });
}

export function LessonPractice({ slug, path, sectionId, result, reload }: {
  slug: string; path: string; sectionId: string; result: LoadState; reload: () => void;
}) {
  const { user, status, refresh } = useSession();
  const [selected, setSelected] = useState<string | null>(null);
  useEffect(() => {
    const readHash = () => setSelected(selectedFromLocation());
    if (window.location.hash === '#' + sectionId) document.getElementById(sectionId)?.scrollIntoView();
    readHash();
    window.addEventListener('hashchange', readHash);
    return () => window.removeEventListener('hashchange', readHash);
  }, [sectionId]);

  function choose(id: string | null) {
    history.replaceState(history.state, '', '#' + (id ? exerciseAnchor(id) : sectionId));
    setSelected(id);
  }

  return <section className="lesson-section practice-section practice-section--workspace"
    id={sectionId} tabIndex={-1} aria-labelledby="practice-title">
    <h2 id="practice-title">{practiceSection.title}</h2>
    {status === 'checking' && <p role="status">Проверяем вход…</p>}
    {status === 'error' && <div className="practice-recovery">
      <p role="status">Не удалось проверить вход.</p>
      <Button onClick={() => void refresh()}>Повторить</Button>
    </div>}
    {status === 'ready' && !user && <div className="practice-gate">
      <span className="practice-gate-icon" aria-hidden="true"><IdentityIcon name="lock"/></span>
      <div className="practice-gate-copy">
        <strong>Практика с помощником</strong>
        <p>Войдите, чтобы получать разбор ошибок и сохранять прогресс.</p>
      </div>
      <a className="practice-gate-login" href={loginHref(path, selected, sectionId)}>
        <CompactMaterialsAction>Войти</CompactMaterialsAction>
      </a>
    </div>}
    <Suspense fallback={<p role="status">Загружаем задания…</p>}>
    {status === 'ready' && user && <ExerciseList key={slug + ':' + user.id} owner={String(user.id)} slug={slug}
      result={result} reload={reload} sectionId={sectionId} selected={selected} choose={choose} onSessionChange={() => void refresh()} path={path}/>}
    {status === 'ready' && !user && <ExerciseList key={slug + ':guest'} owner={null} slug={slug}
      result={result} reload={reload} sectionId={sectionId} selected={selected} choose={choose} onSessionChange={() => void refresh()} path={path}/>}
    </Suspense>
  </section>;
}

type LoadState =
  | { state: 'loading' | 'error' | 'unsupported' | 'unauthorized' }
  | { state: 'ready'; exercises: PublicExercise[]; available: boolean };

async function readBank(slug: string, signal: AbortSignal, owner: string | null): Promise<LoadState> {
  const exercises: PublicExercise[] = [];
  const seen = new Set<string>();
  let available = false;
  let cursor: string | null = null;
  try {
    do {
      const params = new URLSearchParams({ page_size: '20' });
      if (cursor) params.set('cursor', cursor);
      const response = await safeRead('/api/v1/topics/' + encodeURIComponent(slug) + '/exercises/?' + params, {
        credentials: 'same-origin', cache: 'no-store', redirect: 'error',
        headers: { Accept: 'application/json', ...(owner ? { 'X-Practice-Owner': owner } : {}) },
        signal,
      });
      if (response.status === 401) return { state: 'unauthorized' };
      if (!response.ok || !/^application\/json(?:\s*;.*)?$/i.test(response.headers.get('Content-Type') ?? '')) return { state: 'error' };
      available ||= response.headers.get('X-Practice-Available') === '1';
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
    return { state: 'ready', exercises, available: available || exercises.length > 0 };
  } catch {
    return { state: 'error' };
  }
}

function LegacyPracticeFlow({ exercise, id, owner, open, onToggle, onSessionChange }: {
  exercise: PublicExercise; id: string; owner: string; open: boolean;
  onToggle: () => void; onSessionChange: () => void;
}) {
  return <>
    <button className="lesson-answer-toggle" type="button" aria-expanded={open}
      aria-controls={id + '-editor'} onClick={event => {
        event.currentTarget.focus({preventScroll: true});
        onToggle();
      }}>
      {exercise.practice_kind === 'ANSWER_ONLY' ? 'Ввести ответ' : 'Ввести ответ и решение'}
    </button>
    <div id={id + '-editor'} className="practice-flow-body lesson-reveal-expander" aria-hidden={!open} inert={!open}>
      <div className="lesson-reveal-clip">
        <PracticeFlowEditor exercise={exercise} owner={owner} open={open} onSessionChange={onSessionChange}/>
      </div>
    </div>
  </>;
}

function ExerciseList({ owner, slug, selected, choose, path, onSessionChange, sectionId, result, reload }: {
  sectionId: string; result: LoadState; reload: () => void;
  owner: string | null; slug: string; selected: string | null; choose: (id: string | null) => void;
  path: string; onSessionChange: () => void;
}) {
  const login = loginHref(path, selected, sectionId);
  useEffect(() => {
    if (result.state !== 'ready') return;
    if (!selected || (!owner && !result.exercises.some(exercise => exercise.id === selected))) return;
    const card = document.getElementById(exerciseAnchor(selected)) ?? document.getElementById(sectionId);
    const focused = document.activeElement;
    if (focused?.classList.contains('lesson-answer-toggle') && card?.contains(focused)) return;
    if (focused?.closest('.practice-workspace-picker')) return;
    card?.focus({ preventScroll: true });
    card?.scrollIntoView({ block: 'start' });
  }, [result, owner, selected, sectionId]);

  if (result.state === 'loading') return <p role="status">Загружаем задания…</p>;
  if (result.state === 'unauthorized') return <div className="practice-recovery">
    <p role="status">Войдите, чтобы открыть практику.</p><a className="practice-primary" href={login}>Войти</a>
  </div>;
  if (result.state === 'unsupported') return <p role="status">Эта версия заданий пока недоступна на странице урока.</p>;
  if (result.state !== 'ready') return <div className="practice-recovery">
    <p role="status">Не удалось загрузить задания.</p>
    <Button onClick={reload}>Повторить</Button>
  </div>;
  const visible = owner ? [...result.exercises].sort((a, b) =>
    isRetryPractice(a) && isRetryPractice(b)
      ? (a.practice_card && b.practice_card ? 0 : a.difficulty_level - b.difficulty_level) || a.code.localeCompare(b.code)
      : Number(b.practice_policy === 'two-errors-v1') - Number(a.practice_policy === 'two-errors-v1'))
    : result.exercises.filter(exercise => exercise.interaction_mode === 'SELF_CHECK');
  if (!visible.length) return owner ? <p>В этом уроке пока нет заданий.</p> : null;

  const unavailable = selected && !visible.some(exercise => exercise.id === selected);
  const workspaceExercises = owner ? visible.filter(isRetryPractice) : [];
  const legacyExercises = workspaceExercises.length ? visible.filter(exercise => !isRetryPractice(exercise)) : visible;
  return <>
    {owner && unavailable && <p role="status">Выбранное задание больше недоступно.</p>}
    {owner && workspaceExercises.length > 0 && <PracticeWorkspace exercises={workspaceExercises} owner={owner}
      selected={selected} choose={choose} highlightEquation={slug === equationsTopic} onSessionChange={onSessionChange}/>}
    {legacyExercises.length > 0 && <div className="practice-exercises">
      {legacyExercises.map(exercise => {
        const form = exerciseForm(exercise);
        const id = exerciseAnchor(exercise.id);
        const open = selected === exercise.id;
        const pilot = exercise.practice_policy === 'two-errors-v1';
        const flow = exercise.practice_flow === 'answer-first-v2' && exercise.version === 3;
        const pilotAction = exercise.code === 'g6_line_01' ? 'Ввести координату'
          : exercise.code === 'g6_balance_01' ? 'Ввести уравнение' : 'Записать решение';
        return <article className={'worked-example practice-exercise' + (flow ? ' practice-flow-card lesson-reveal' : '')}
          id={id} key={exercise.exercise_version.id}
          aria-labelledby={id + '-statement'} tabIndex={-1} data-pilot={pilot || undefined}
          data-open={flow ? open : undefined}>
          <h3 id={id + '-statement'}>{renderFractions(exercise.statement)}</h3>
          {!owner ? <p>Самопроверка. Для показа ответа из банка <a href={loginHref(path, exercise.id, sectionId)}>войдите</a>.</p>
            : !form ? <p>Такая форма решения пока недоступна.</p> : flow ?
              <LegacyPracticeFlow exercise={exercise} id={id} owner={owner} open={open}
                onToggle={() => choose(open ? null : exercise.id)} onSessionChange={onSessionChange}/>
            : <>
              <Button className="practice-toggle" aria-expanded={open} aria-controls={id + '-editor'} onClick={() => choose(open ? null : exercise.id)}>
                {open ? 'Свернуть' : pilot ? pilotAction : form.mode === 'self-check' ? 'Самопроверка' : form.mode === 'final-answer' ? 'Ввести ответ'
                  : form.mode === 'structured-solution' ? 'Заполнить решение' : 'Записать шаги'}
              </Button>
              <div id={id + '-editor'} hidden={!open}>
                {open && <Suspense fallback={<p role="status">Загружаем задание…</p>}>
                  <PracticeEditor form={form} exercise={exercise} owner={owner} login={login} onSessionChange={onSessionChange}/>
                </Suspense>}
              </div>
            </>}
        </article>;
      })}
    </div>}
  </>;
}
