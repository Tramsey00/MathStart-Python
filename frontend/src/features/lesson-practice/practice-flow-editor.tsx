import {safeRead} from '../../shared/api/safe-read';
import {MaterialsButton} from '../public-pages/home-materials-link';
import { Component, lazy, Suspense, useEffect, useEffectEvent, useId, useRef, useState, type FormEvent, type ReactNode } from 'react';
import type {DiagnosticStep} from './practice-workspace';
import { createApiClient } from '../../shared/api/client';
import { renderFractions } from './practice-fractions';
import { BankFigure } from './bank-figure';
import { isRetryPractice, type PracticeFigure, type PublicExercise } from '../../shared/exercise/dispatcher';
import { LessonSource } from '../../shared/lesson/source-renderer';
import { fractionNode, mathExpression, mathToken, powerNode, rootNode } from '../../shared/lesson/math-notation.mjs';
import { Button } from '../../shared/ui/components';
import { useProgressSummary } from '../identity/progress-summary';
import type { SolutionDocument, SolutionEditorHandle } from './solution-editor';
import './practice-flow.css';

const SolutionEditor = lazy(() => import('./solution-editor').then(module => ({default: module.SolutionEditor})));

class EditorBoundary extends Component<{children: ReactNode}, {unavailable: boolean}> {
  state = {unavailable: false};
  static getDerivedStateFromError() { return {unavailable: true}; }
  render() {
    return this.state.unavailable ? <p role="status">Редактор решения недоступен.</p> : this.props.children;
  }
}

type Review = { outcome: 'CORRECT' | 'POSSIBLE_ISSUE' | 'INSUFFICIENT'; message: string };
type Work = {
  answer_revision: number;
  solution_revision: number;
  answer: string;
  solution: SolutionDocument;
  confirmation_id: string | null;
  answer_result: 'PENDING' | 'CORRECT' | 'WRONG' | 'UNSUPPORTED' | 'INDETERMINATE' | null;
  solution_result: Review | null;
  wrong_count?: number;
  can_reveal?: boolean;
  analysis?: {title?: string | null; error_step?: number | null; error_fragment?: string | null; explanation: string};
  revealed?: boolean;
  revealed_without_work?: boolean;
  completed_after_reveal?: boolean;
  diagnosis_target?: string;
  check_receipt?: {answer_revision: number; outcome: NonNullable<Work['answer_result']> | Review['outcome']};
  answer_help?: {hint?: string | null; revealed?: {answer: string; steps: string[]; figure?: PracticeFigure}};
};
type SubmittedWork = {state: Work; next_answer_revision: number; next_solution_revision: number};
type Check =
  | {kind: 'reveal'; body: {answer_revision: number}}
  | {kind: 'assess'; body: {answer_revision: number; answer: string; solution?: SolutionDocument}; snapshot?: SolutionDocument}
  | {kind: 'diagnose'; body: {answer_revision: number; solution_revision: number;
      attempt_id: string; solution: SolutionDocument}};

const blankSolution: SolutionDocument = {version: 1, paragraphs: []};

const identity = createApiClient();

class PracticeRequestError extends Error {
  constructor(readonly status: number) { super('Practice request failed'); }
}

async function exchange(path: string, signal: AbortSignal, operation?: {
  body: Check['body']; owner: string;
}, expectedOwner?: string, diagnosticToken?: string, onSubmit?: () => void): Promise<SubmittedWork> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (expectedOwner !== undefined) headers['X-Practice-Owner'] = expectedOwner;
  if (diagnosticToken) headers[path.startsWith('/api/v1/adaptive/') ? 'X-Training-Step' : 'X-Diagnostic-Step'] = diagnosticToken;
  if (operation) {
    const current = await identity.call('get_me', { signal });
    if (!current.ok) throw new PracticeRequestError(current.error.status ?? 503);
    if (String(current.value.data.id) !== operation.owner) throw new PracticeRequestError(401);
    const csrf = await identity.call('get_csrf', { signal });
    if (!csrf.ok) throw new PracticeRequestError(csrf.error.status ?? 503);
    headers['X-CSRFToken'] = csrf.value.data.csrf_token;
    headers['Content-Type'] = 'application/json';
  }
  onSubmit?.();
  const response = await safeRead(path, {
    credentials: 'same-origin', cache: 'no-store', redirect: 'error', headers, signal,
    ...(operation ? { method: 'POST', body: JSON.stringify(operation.body) } : {}),
  });
  if (!response.ok) throw new PracticeRequestError(response.status);
  const value = await response.json();
  if (value?.meta?.version !== 'http-v1' || !value.data) throw new PracticeRequestError(503);
  return value.data;
}

function hasSolution(document: SolutionDocument) {
  return document.paragraphs.some(({runs}) =>
    runs.some(run => /[\p{L}\p{N}]/u.test(run.type === 'text'
      ? run.text : run.latex.replace(/\\[a-zA-Z]+/g, ''))));
}

function solutionKey(document: SolutionDocument) {
  return JSON.stringify(document.paragraphs.map(({runs}) =>
    runs.map(run => run.type === 'text' ? ['text', run.text] : ['math', run.latex])));
}

function authorMath(expression: string) {
  const tokens = expression.match(/\d+|[-−+()=x]/g) ?? [];
  return <LessonSource nodes={[mathExpression(tokens.map(token =>
    mathToken(/^\d+$/.test(token) ? 'mn' : token === 'x' ? 'mi' : 'mo', token === '-' ? '−' : token)))]}/>;
}

// Keep Latin variables and mathematical operators in MathML, outside Cyrillic prose.
const fractionSource = /\\frac\{[+\-−\dxх() \t.,]+\}\{[+\-−\dxх() \t.,]+\}/u.source;
const practiceMathRun = new RegExp(
  String.raw`((?<![\p{L}\p{N}])(?:[+\-−][ \t]*)?(?:${fractionSource}|[\da-zA-Zх]|\((?=[ \t]*[+\-−\da-zA-Zх(]))`
  + String.raw`(?:(?:${fractionSource}|[\da-zA-Zх²³√±≤≥<>:()+\-−=×·*/ \t.,])*(?:${fractionSource}|[\da-zA-Zх²³)]))?)(?![\p{L}\p{N}])`,
  'u',
);
const formulaToken = new RegExp(
  fractionSource + String.raw`|\d+(?:[.,]\d+)?|[a-zA-Zх²³√±≤≥<>:+\-−=×·*()/.,]`,
  'gu',
);

function practiceMathNodes(expression: string): ReturnType<typeof mathToken>[] {
  return (expression.match(formulaToken) ?? []).map(token => {
    const fraction = /^\\frac\{([^{}]+)\}\{([^{}]+)\}$/u.exec(token);
    if (fraction) return fractionNode(practiceMathNodes(fraction[1]!), practiceMathNodes(fraction[2]!));
    if (/^\d/u.test(token)) return mathToken('mn', token);
    if (/^[a-zA-Zх]$/u.test(token)) return mathToken('mi', token === 'х' ? 'x' : token);
    return mathToken('mo', token === '-' ? '−' : token);
  });
}

export function splitPracticeEquation(text: string) {
  const parts = text.split(practiceMathRun);
  const index = parts.findIndex((part, position) => position % 2 === 1 && part.includes('='));
  const expression = parts[index];
  if (!expression) return null;
  const before = parts.slice(0, index).join('').trimEnd();
  const remaining = parts.slice(index + 1).join('');
  const punctuation = remaining.match(/^[.,;:!?]/u)?.[0] ?? '';
  return { before, expression, punctuation, after: remaining.slice(punctuation.length).trimStart() };
}

export function renderPracticeMath(text: string, keepEndPunctuation = false) {
  return renderFractions(text, part => renderMathRun(part, keepEndPunctuation));
}

function renderMathRun(text: string, keepEndPunctuation: boolean) {
  const parts = text.split(practiceMathRun);
  return parts.map((part, index) => {
    if (index % 2 === 0) return keepEndPunctuation && index > 0 ? part.replace(/^[.,;:!?]/u, '') : part;
    const punctuation = keepEndPunctuation ? parts[index + 1]?.match(/^[.,;:!?]/u)?.[0] : undefined;
    // Keep fractions atomic. Allow long equalities to wrap between operations.
    const chunks = part.length > 14 && !part.includes('\\frac')
      ? part.split(/(?<=[=≤≥<>]| [−+·])\s*/u).filter(Boolean) : [part];
    return chunks.map((chunk, position) => {
      const nodes = practiceMathNodes(chunk);
      if (!nodes.length) return chunk;
      return <span key={position}>
        {position > 0 && <wbr/>}
        <LessonSource nodes={[mathExpression(nodes)]}/>
        {position === chunks.length - 1 && punctuation}
      </span>;
    });
  });
}

function authorStep(text: string, staged: boolean, formulaRow = false) {
  if (staged) {
    // The legacy row splitter cannot see the boundaries of compound quotients.
    if (formulaRow && !/[/:]/u.test(text)) {
      const parts = text.split(practiceMathRun);
      const formula = parts.at(-2);
      const ending = parts.at(-1) ?? '';
      if (formula?.includes('=') && /^\.?\s*$/u.test(ending)) {
        const explanation = parts.slice(0, -2).join('');
        return <>{renderPracticeMath(explanation)}
          <span className="practice-flow-step-formula">{renderPracticeMath(formula)}{ending}</span>
        </>;
      }
    }
    return renderPracticeMath(text);
  }

  const match = /^(.*?)([-−+\dx() ]+=\s*[-−+\dx() ]+)([.]?)$/u.exec(text);
  return match?.[2] ? <>{match[1]}{authorMath(match[2])}{match[3]}</> : renderFractions(text);
}

export type PracticeAnalysis = NonNullable<Work['analysis']>;

// Only an active reservation for this exact revision can turn the indicator on.
export function watchAnalysis(path: string, owner: string, revision: number, signal: AbortSignal, show: () => void) {
  let timer = window.setTimeout(poll, 300);
  signal.addEventListener('abort', () => window.clearTimeout(timer), {once: true});
  async function poll() {
    if (signal.aborted) return;
    try {
      const response = await safeRead(path + 'analysis/?answer_revision=' + revision, {
        signal, credentials: 'same-origin', cache: 'no-store', redirect: 'error',
        headers: {'X-Practice-Owner': owner, Accept: 'application/json'},
      });
      if (!response.ok) return;
      const pending = (await response.json())?.data?.pending;
      if (signal.aborted) return;
      if (pending === true) show();
      else if (pending === false) timer = window.setTimeout(poll, 650);
    } catch { /* The assessment response remains authoritative. */ }
  }
}

function explanationMath(text: string) {
  const notation = text.replace(/\\[()[\]]/gu, '').replace(/\\(?:leq|le)\b/gu, '≤')
    .replace(/\\(?:geq|ge)\b/gu, '≥').replace(/\\cdot\b/gu, '·').replace(/\\times\b/gu, '×');
  // Keep the existing renderer for prose, fractions and equation runs.
  const special = /(\\sqrt\{[\da-zA-Zх +−*()-]+\}|√(?:\d+|[a-zA-Zх])|(?:\d+|[a-zA-Zх])(?:[²³]|\^(?:\{[−-]?\d+\}|\d+)))/gu;
  return notation.split(special).map((part, index) => {
    if (index % 2 === 0) return renderPracticeMath(part);
    const power = /^(\d+|[a-zA-Zх])(?:\^)?(.+)$/u.exec(part);
    const radicand = power ? [] : practiceMathNodes(part.replace(/^\\sqrt\{|^√|\}$/gu, ''));
    if (!power && !radicand.length) return part;
    const node = power
      ? powerNode(practiceMathNodes(power[1]!), practiceMathNodes(power[2]!.replace(/[{}]/gu, '')
          .replace('²', '2').replace('³', '3')))
      : rootNode(radicand);
    return <LessonSource key={index} nodes={[mathExpression([node])]}/>;
  });
}

export function PracticeFeedback({ analysis }: { analysis: PracticeAnalysis | null }) {
  return <section className="practice-flow-analysis" role="status" aria-atomic="true">
    {analysis ? <>
      <h4>
        <svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none"
          stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
          <path d="M9 17c0-4-4-4-4-9a7 7 0 0 1 14 0c0 5-4 5-4 9H9Zm1 4h4M10 9l2 2 2-2m-2 2v6"/>
        </svg>
        Разбор ошибки
      </h4>
      <div className="practice-analysis-content"><div>
        {analysis.title && <p className="practice-flow-error-type">{analysis.title}</p>}
        <div className="practice-flow-explanation">
          {analysis.explanation.split(/\r?\n\s*\r?\n/u).map((part, index) =>
            <p key={index}>{explanationMath(part)}</p>)}
        </div>
      </div></div>
    </> : <span className="practice-analysis-pending">Анализируем твоё решение<span aria-hidden="true"><i>.</i><i>.</i><i>.</i></span></span>}
  </section>;
}

export function PracticeCheckmark() {
  return <svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor"
    strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d="m3.5 8 3 3 6-6"/></svg>;
}

export function PracticeFlowEditor({
  diagnostic, exercise, owner, open, onCompletion, onSessionChange, emptyAnswerMessage = 'Введи ответ.', trailingResultCheckmark = false,
}: {
  exercise: PublicExercise; owner: string; open: boolean; emptyAnswerMessage?: string; trailingResultCheckmark?: boolean;
  diagnostic?: DiagnosticStep | undefined;
  onCompletion?: (status: 'started' | 'independent' | 'assisted') => void; onSessionChange: () => void;
}) {
  const id = useId();
  const {refresh: refreshProgressSummary} = useProgressSummary();
  const path = (diagnostic?.training ? '/api/v1/adaptive/' : '/api/v1/practice/') + encodeURIComponent(exercise.exercise_version.id) + '/submitted/';
  const withSolution = exercise.practice_kind === 'ANSWER_AND_SOLUTION';
  const staged = isRetryPractice(exercise);
  const [submitted, setSubmitted] = useState<SubmittedWork | null>(null);
  const [answer, setAnswer] = useState('');
  const [solution, setSolution] = useState(blankSolution);
  const [answerEdited, setAnswerEdited] = useState(false);
  const [solutionEdited, setSolutionEdited] = useState(false);
  const [checking, setChecking] = useState<Check['kind'] | 'load' | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [submittedRevision, setSubmittedRevision] = useState<number>();
  const [problem, setProblem] = useState<{kind: Check['kind'] | 'load'; text: string} | null>(null);
  const [celebration, setCelebration] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const result = useRef<HTMLDivElement>(null);
  const editor = useRef<SolutionEditorHandle>(null);
  const lifetime = useRef<AbortController | null>(null);
  const running = useRef(false);
  const started = useRef(false);
  const initialRead = useRef<AbortController | null>(null);
  const retries = useRef<Partial<Record<Check['kind'], Check>>>({});
  const visible = useRef(open);
  visible.current = open;

  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller;
    setSubmittedRevision(undefined);
    return () => {
      controller.abort();
      running.current = false;
      started.current = false;
    };
  }, [path, owner]);

  useEffect(() => {
    setAnalyzing(false);
    if (!open || submittedRevision === undefined) return;
    const controller = new AbortController();
    watchAnalysis(path, owner, submittedRevision, controller.signal, () => setAnalyzing(true));
    return () => controller.abort();
  }, [path, owner, open, submittedRevision]);

  const openForm = useEffectEvent(() => {
    if (!started.current) {
      started.current = true;
      void run();
    }
  });

  useEffect(() => {
    if (open) openForm();
    else {
      setCelebration(null);
      // Keep mounted drafts and in-flight writes. Only a pending first read is disposable.
      if (initialRead.current) {
        initialRead.current.abort();
        initialRead.current = null;
        running.current = false;
        started.current = false;
      }
    }
  }, [open, path, owner]);

  useEffect(() => {
    if (!celebration) return;
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (reducedMotion.matches) {
      setCelebration(null);
      return;
    }
    const stopCelebration = () => { if (reducedMotion.matches) setCelebration(null); };
    reducedMotion.addEventListener('change', stopCelebration);
    return () => reducedMotion.removeEventListener('change', stopCelebration);
  }, [celebration]);

  function diagnosis(work: SubmittedWork, snapshot: SolutionDocument): Check | undefined {
    const target = work.state.diagnosis_target;
    if (!target || !hasSolution(snapshot)) return;
    const pending = retries.current.diagnose;
    const key = solutionKey(snapshot);
    if (pending?.kind === 'diagnose' && pending.body.attempt_id === target
        && solutionKey(pending.body.solution) === key) return pending;
    const sameSubmission = work.state.solution_result && key === solutionKey(work.state.solution);
    return {kind: 'diagnose', body: {answer_revision: work.state.answer_revision,
      solution_revision: sameSubmission ? work.state.solution_revision : work.next_solution_revision,
      attempt_id: target, solution: snapshot}};
  }

  async function run(check?: Check) {
    if (!lifetime.current || running.current) return;
    running.current = true;
    diagnostic?.onBusy(true);
    setChecking(check?.kind ?? 'load');
    setProblem(null);
    const read = check ? null : new AbortController();
    initialRead.current = read;
    const lifetimeSignal = read ? AbortSignal.any([lifetime.current.signal, read.signal]) : lifetime.current.signal;
    // Allow time for authentication, assessment and persistence around the 20s provider deadline.
    const revision = !diagnostic && staged && check?.kind === 'assess' && check.body.solution
      ? check.body.answer_revision : undefined;
    const signal = AbortSignal.any([lifetimeSignal, AbortSignal.timeout(revision === undefined ? 25_000 : 35_000)]);
    let active = check;
    if (check) retries.current[check.kind] = check;
    let focusAnswer = false;
    let focusResult = false;
    const expectedOwner = staged ? owner : undefined;
    try {
      const next = await exchange(check ? path + check.kind + '/' : path, signal,
        check && {body: check.body, owner}, expectedOwner, diagnostic?.training || check?.kind === 'assess' ? diagnostic?.token : undefined,
        revision === undefined ? undefined : () => setSubmittedRevision(revision));
      if (lifetimeSignal.aborted) return;
      setSubmitted(next);
      if (check?.kind === 'assess') {
        const revision = check.body.answer_revision;
        const receipt = next.state.check_receipt;
        const outcome = receipt?.answer_revision === revision ? receipt.outcome
          : next.state.answer_revision === revision ? next.state.answer_result : null;
        // Assessment stores this result and the Progress projection in the same commit.
        if (outcome && outcome !== 'PENDING') void refreshProgressSummary();
      }
      focusResult = staged && check?.kind === 'assess' && next.state.answer_result === 'CORRECT';
      if (check && (check.kind !== 'assess' || next.state.answer_result !== 'PENDING')) {
        delete retries.current[check.kind];
      }
      if (!check) {
        setAnswer(next.state.answer);
        setSolution(next.state.solution);
      } else if (check.kind === 'assess'
          && (next.state.check_receipt?.answer_revision ?? check.body.answer_revision) === next.state.answer_revision) {
        const isCurrentAnswer = input.current?.value === next.state.answer;
        setAnswerEdited(!isCurrentAnswer);
        if (staged && check.body.solution
            && solutionKey(check.body.solution) === solutionKey(next.state.solution)
            && solutionKey(editor.current?.readSnapshot() ?? solution) === solutionKey(next.state.solution)) {
          setSolutionEdited(false);
        }
        const confirmation = next.state.confirmation_id;
        if (isCurrentAnswer && visible.current && next.state.answer_result === 'CORRECT' && confirmation
            && confirmation !== submitted?.state.confirmation_id) setCelebration(confirmation);
        focusAnswer = isCurrentAnswer && ['WRONG', 'UNSUPPORTED', 'INDETERMINATE'].includes(next.state.answer_result ?? '');
        const followUp = next.state.answer_result === 'WRONG' && check.snapshot
          ? diagnosis(next, check.snapshot) : undefined;
        if (followUp?.kind === 'diagnose') {
          active = followUp;
          retries.current.diagnose = followUp;
          setChecking('diagnose');
          const reviewed = await exchange(path + 'diagnose/', signal, {body: followUp.body, owner}, expectedOwner);
          if (lifetimeSignal.aborted) return;
          setSubmitted(reviewed);
          delete retries.current.diagnose;
          if (reviewed.state.answer_revision === followUp.body.answer_revision
              && reviewed.state.solution_revision === followUp.body.solution_revision) setSolutionEdited(false);
        }
      } else if (check.kind === 'diagnose' && check.body.answer_revision === next.state.answer_revision
          && check.body.solution_revision === next.state.solution_revision
          && solutionKey(editor.current?.readSnapshot() ?? solution) === solutionKey(check.body.solution)) {
        setSolutionEdited(false);
      }
    } catch (error) {
      if (lifetimeSignal.aborted) return;
      const status = error instanceof PracticeRequestError ? error.status : null;
      if (status === 401 || status === 403) onSessionChange();
      if (status === 400 && active?.kind === 'assess') {
        delete retries.current.assess;
        setProblem({kind: 'assess', text: formatHint});
        focusAnswer = true;
        return;
      }
      if (status === 409 && active) {
        try {
          const latest = await exchange(path, signal, undefined, expectedOwner, diagnostic?.training ? diagnostic.token : undefined);
          if (lifetimeSignal.aborted) return;
          setSubmitted(latest);
          if (active.kind === 'assess' && latest.state.answer_revision >= active.body.answer_revision
              && latest.state.answer_result && latest.state.answer_result !== 'PENDING') {
            void refreshProgressSummary();
          }
          delete retries.current[active.kind];
          if (staged && latest.state.answer_result === 'CORRECT') {
            focusResult = true;
            setAnswer(latest.state.answer);
            setAnswerEdited(false);
            return;
          }
          if (latest.state.answer !== input.current?.value) setAnswerEdited(true);
          if (solutionKey(latest.state.solution) !== solutionKey(solution)) setSolutionEdited(true);
          setProblem({kind: active.kind, text: 'В другой вкладке проверили другую запись. Проверь этот ввод ещё раз.'});
          return;
        } catch (readError) {
          if (lifetimeSignal.aborted) return;
          if (staged && readError instanceof PracticeRequestError
              && (readError.status === 401 || readError.status === 403)) onSessionChange();
        }
      }
      setProblem({kind: active?.kind ?? 'load', text: !active ? 'Не удалось открыть задание.'
        : active.kind === 'diagnose' ? 'Разбор сейчас недоступен. Попробуй ещё раз.'
        : 'Не удалось проверить ответ. Попробуй ещё раз.'});
    } finally {
      if (!lifetimeSignal.aborted) {
        initialRead.current = null;
        setSubmittedRevision(undefined);
        setAnalyzing(false);
        running.current = false;
        setChecking(null);
        diagnostic?.onBusy(false);
        if (visible.current && (focusResult || focusAnswer)) {
          requestAnimationFrame(() => {
            if (!visible.current) return;
            if (focusResult) result.current?.focus({preventScroll: true});
            else input.current?.focus();
          });
        }
      }
    }
  }

  const state = submitted?.state;
  const confirmed = state?.answer_result === 'CORRECT' && Boolean(state.confirmation_id);
  useEffect(() => {
    if (confirmed && typeof state?.completed_after_reveal === 'boolean') {
      onCompletion?.(state.completed_after_reveal ? 'assisted' : 'independent');
    } else if (state?.wrong_count) {
      onCompletion?.('started');
    }
  }, [confirmed, state?.completed_after_reveal, state?.wrong_count, onCompletion]);

  const verdict = state && !answerEdited && answer === state.answer ? state.answer_result : null;
  const answerAccepted = verdict === 'CORRECT';
  const completion = staged && confirmed ? state : null;
  const review = verdict === 'WRONG' && !solutionEdited
    && state && solutionKey(solution) === solutionKey(state.solution) ? state.solution_result : null;
  const revealed = staged && state?.revealed;
  const wrongCount = state?.wrong_count ?? 0;
  const showEditor = withSolution && (!staged || (wrongCount > 0 && !revealed));
  const help = staged || verdict === 'WRONG' ? state?.answer_help : undefined;
  const authorSolution = !staged || revealed ? help?.revealed : undefined;
  const singleAuthorStep = staged && !withSolution && authorSolution?.steps.length === 1 ? authorSolution.steps[0] : undefined;
  const revealedReview = withSolution && revealed ? state?.solution_result : null;
  const reviewPlaceholder = revealedReview?.outcome === 'INSUFFICIENT'
    && revealedReview.message === 'Запись получена. В пилоте реальный разбор пока недоступен.';
  const revealedReviewMessage = reviewPlaceholder
    ? (state?.revealed_without_work ? null : 'Ход решения получен. Разбор пока недоступен.')
    : revealedReview?.message;
  const analysis = !diagnostic && checking === null && verdict === 'WRONG' && !solutionEdited
    && state && solutionKey(solution) === solutionKey(state.solution) ? state.analysis : undefined;
  const canDiagnose = verdict === 'WRONG' && Boolean(state?.diagnosis_target);
  const resumeAnswer = staged && state?.answer_result === 'PENDING';
  const combined = staged && showEditor && !answerAccepted;
  const busy = checking !== null;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (diagnostic?.readOnly || !submitted || answerAccepted || running.current) return;
    if (resumeAnswer && state) {
      void run({kind: 'assess', body: {answer_revision: state.answer_revision, answer: state.answer,
        ...(state.solution.paragraphs.length ? {solution: state.solution} : {})}});
      return;
    }
    const value = input.current?.value;
    if (!value?.trim()) {
      setProblem({kind: 'assess', text: emptyAnswerMessage});
      input.current?.focus();
      return;
    }
    const pending = retries.current.assess;
    if (pending?.kind === 'assess' && pending.body.answer === value) {
      void run(pending);
      return;
    }
    const snapshot = showEditor ? editor.current?.readSnapshot() : null;
    if (staged && showEditor && !snapshot && hasSolution(solution)) {
      setProblem({kind: 'diagnose', text: 'Не удалось прочитать запись. Проверь решение и повтори отправку.'});
      return;
    }
    if (snapshot) setSolution(snapshot);
    const document = snapshot && hasSolution(snapshot) ? snapshot : undefined;
    const answerRevision = !staged && state && !answerEdited && value === state.answer
      && (state.answer_result === 'PENDING' || state.diagnosis_target)
      ? state.answer_revision : submitted.next_answer_revision;
    void run({kind: 'assess', body: {answer_revision: answerRevision, answer: value,
      ...(staged && document ? {solution: document} : {})},
      ...(!staged && document ? {snapshot: document} : {})});
  };

  function submitSolution(document?: SolutionDocument) {
    if (!submitted || !state?.diagnosis_target || input.current?.value !== state.answer || running.current) return;
    const snapshot = document ?? editor.current?.readSnapshot();
    if (!snapshot) return;
    const pending = retries.current.diagnose;
    const check = pending?.kind === 'diagnose' && pending.body.attempt_id === state.diagnosis_target
      ? pending : diagnosis(submitted, snapshot);
    if (!check) return;
    setSolution(snapshot);
    void run(check);
  }

  const answerFeedbackId = id + '-answer-status';
  const solutionHintId = id + '-solution-hint';
  const formatHint = exercise.answer_form && exercise.answer_form !== 'INTEGER' ? ({
    FRACTION: 'Запиши дробь в виде a/b с положительным знаменателем.',
    REDUCED: 'Запиши несократимую дробь a/b с положительным знаменателем.',
    PAIR: 'Запиши координаты по порядку через точку с запятой.',
    ROOTS: 'Раздели два различных корня точкой с запятой.',
    RADICAL: 'Используй запись a√b или a*sqrt(b).',
    INTERVAL: 'Раздели границы точкой с запятой и укажи скобки.',
    UNION: 'Соедини два промежутка знаком ∪ или U. Раздели границы точкой с запятой.',
  })[exercise.answer_form] : exercise.practice_flow === 'answer-first-v2' && !withSolution
    ? 'Запиши координату целым числом.' : 'Запиши ответ целым числом.';
  const feedback = { WRONG: 'Пока не сходится', UNSUPPORTED: formatHint,
    INDETERMINATE: 'Не удалось однозначно проверить запись. ' + formatHint,
    PENDING: 'Ответ ещё проверяется. Можно повторить запрос.', CORRECT: 'Ответ верный' } as const;
  const answerMessage = problem?.kind === 'assess' ? problem.text
    : resumeAnswer ? feedback.PENDING : verdict ? feedback[verdict] : null;
  const retryFeedback = !diagnostic?.readOnly && staged && verdict === 'WRONG' && problem?.kind !== 'assess';
  const retryHint = withSolution && wrongCount === 1 && !revealed
    ? 'Попробуй записать решение, а потом ещё раз ответ.'
    : 'Попробуй ещё раз.';
  const diagnosisMessage = canDiagnose && (checking === 'diagnose' ? 'Разбираем ход решения…'
    : problem?.kind === 'diagnose' ? problem.text : staged
      ? (!hasSolution(solution) ? 'Запиши, как ты получил ответ.' : null)
      : review?.message || (hasSolution(solution)
        ? 'Можно отправить ход решения на разбор.' : null));
  const invalid = verdict === 'WRONG' || verdict === 'UNSUPPORTED'
    || (problem?.kind === 'assess' && (!answer.trim() || problem.text === formatHint));
  if (!submitted) return <div className="practice-flow practice-flow-loading">
    <p role="status">{problem?.text || 'Загружаем задание…'}</p>
    {problem && <Button disabled={busy} onClick={() => void run()}>Повторить</Button>}
  </div>;

  const assisted = completion?.completed_after_reveal === true;
  const checkmarkAfterText = trailingResultCheckmark && Boolean(completion);
  const success = <span className="practice-flow-success" data-assisted={assisted ? '' : undefined}>
    {!checkmarkAfterText && <PracticeCheckmark/>}
    {assisted ? 'Верно после раскрытия' : checkmarkAfterText ? 'Верно' : feedback.CORRECT}
    {checkmarkAfterText && <PracticeCheckmark/>}
    {open && celebration && celebration === state?.confirmation_id && <span className="practice-success-burst"
      aria-hidden="true" onAnimationEnd={() => setCelebration(null)}>
      <i/><i/><i/><i/><i/><i/>
    </span>}
  </span>;
  const archived = diagnostic?.readOnly;
  const Container = completion || archived ? 'div' : 'form';

  return <Container className="practice-flow" onSubmit={completion || archived ? undefined : submit}>
    {completion ? <div className="practice-flow-result" ref={result} tabIndex={-1} role="group"
      aria-labelledby={id + '-result'}>
      <div className="practice-flow-result-line" id={id + '-result'}>
        <dl className="practice-flow-result-answer">
          <dt>Ваш ответ:</dt>
          <dd>{renderPracticeMath(completion.answer.trim())}</dd>
        </dl>
        {success}
      </div>
    </div> : archived ? <div className="practice-flow-result">
      <div className="practice-flow-result-line">
        <dl className="practice-flow-result-answer">
          <dt>Ваш ответ:</dt><dd>{renderPracticeMath(answer)}</dd>
        </dl>
        <span className="practice-flow-wrong">Неверно</span>
      </div>
    </div> : <div className="practice-field practice-flow-answer">
      <label htmlFor={id + '-answer'}>Ответ</label>
      {exercise.answer_form && exercise.answer_form !== 'INTEGER' && <p className="practice-help">
        {renderFractions(formatHint)}
        {formatHint.includes('a/b') && ' Для ввода используй знак «/».'}
      </p>}
      <div className="practice-flow-actions">
        <input ref={input} id={id + '-answer'} name="answer" type="text" value={answer} maxLength={512}
          autoComplete="off" spellCheck={false} readOnly={busy || answerAccepted}
          aria-invalid={invalid || undefined}
          aria-describedby={answerMessage ? answerFeedbackId : undefined}
          onChange={event => {
            setAnswer(event.target.value);
            setAnswerEdited(true);
            setProblem(null);
            setCelebration(null);
          }}/>
        <MaterialsButton type="submit" className="practice-flow-submit" data-primary
          aria-busy={checking === 'assess' || undefined} disabled={busy || answerAccepted}>
          {resumeAnswer ? 'Повторить проверку' : combined ? 'Проверить решение и ответ' : 'Проверить ответ'}
        </MaterialsButton>
      </div>
      {/\d\s*\/\s*\d/u.test(answer) && <div className="practice-answer-preview">
        <span>Предпросмотр</span> {renderFractions(answer)}
      </div>}
      <p id={answerFeedbackId} className={'practice-flow-feedback' + (retryFeedback ? ' practice-flow-retry-feedback' : '')} role="status">
        {analysis || analyzing ? <span className="practice-flow-wrong">Неверно</span>
          : answerAccepted && problem?.kind !== 'assess' ? success
          : retryFeedback ? <>
            <span className="practice-flow-wrong">{feedback.WRONG}.</span>{' '}
            <span className="practice-flow-retry-hint">{retryHint}</span>
          </> : verdict === 'WRONG' && problem?.kind !== 'assess'
            ? <span className="practice-flow-wrong">{feedback.WRONG}</span> : answerMessage && renderFractions(answerMessage)}
      </p>
    </div>}
    {!archived && !completion && showEditor && <div className="practice-flow-solution">
      <EditorBoundary><Suspense fallback={<p role="status">Загружаем редактор решения…</p>}>
        <SolutionEditor ref={editor} document={solution} readOnly={busy || answerAccepted} genericPower={staged}
          {...(staged && diagnosisMessage ? {describedBy: solutionHintId} : {})}
          onChange={value => {
            setSolution(value);
            setSolutionEdited(true);
            if (problem?.kind === 'diagnose') setProblem(null);
          }}/>
      </Suspense></EditorBoundary>
      {!canDiagnose && problem?.kind === 'diagnose' && <p className="practice-help" role="status">{problem.text}</p>}
      {canDiagnose && <div className={staged ? 'practice-diagnosis-actions' : 'practice-diagnosis-legacy'}>
        <p className="practice-help practice-flow-diagnosis-message" id={solutionHintId} role="status">
          {diagnosisMessage}
        </p>
        {(!review || problem?.kind === 'diagnose') && <Button className="practice-flow-submit"
          aria-busy={checking === 'diagnose' || undefined} disabled={busy || !hasSolution(solution)}
          aria-describedby={diagnosisMessage ? solutionHintId : undefined} onClick={() => submitSolution()}>
          Отправить на разбор
        </Button>}
      </div>}
    </div>}
    {(analysis || (open && analyzing)) && <PracticeFeedback analysis={analysis ?? null}/>}
    {!diagnostic && state?.can_reveal && <Button type="button" disabled={busy}
      onClick={() => void run({kind: 'reveal', body: {answer_revision: state.answer_revision}})}>
      Показать решение
    </Button>}
    {problem?.kind === 'reveal' && <p role="status">Не удалось открыть решение.</p>}
    {revealedReviewMessage
      ? <section className="practice-flow-review" aria-labelledby={id + '-review-title'}>
        <h4 id={id + '-review-title'}>Разбор вашего решения</h4>
        <p role="status">{revealedReviewMessage}</p>
      </section>
      : authorSolution && state?.revealed_without_work && <p className="practice-flow-review" role="status">Ход решения не отправлен</p>}
    {help?.hint && <p className="practice-help" role="status">{renderFractions(help.hint)}</p>}
    {authorSolution && <section className={staged ? 'practice-flow-revealed' : 'lesson-reveal-content practice-flow-revealed'} aria-labelledby={id + '-author-title'}>
      <h4 id={id + '-author-title'} className={staged ? 'ms-example-title' : undefined}>{staged ? 'Решение:' : 'Авторское решение'}</h4>
      {singleAuthorStep !== undefined
        ? <p className="ms-math-row">{authorStep(singleAuthorStep, staged)}</p>
        : <ol>{authorSolution.steps.map((step, index) => <li className="ms-math-row" key={index}>{authorStep(step, staged, staged)}</li>)}</ol>}
      {authorSolution.figure && <BankFigure figure={authorSolution.figure}/>}
      <p className="practice-flow-final-answer">
        {staged ? <span>Правильный ответ:</span> : <strong>Ответ</strong>}{' '}
        <span className="practice-flow-final-value">
          {staged ? renderPracticeMath(authorSolution.answer)
            : /^[+−-]?\d+$/u.test(authorSolution.answer) ? authorMath(authorSolution.answer) : renderFractions(authorSolution.answer)}
        </span>
      </p>
    </section>}
  </Container>;
}
