import {safeRead} from '../../shared/api/safe-read';
import {LessonOffer} from './adaptive-api';
import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react';
import type { PilotStatus, PublicExercise } from '../../shared/exercise/dispatcher';
import { BankFigure } from './bank-figure';
import { PracticeCheckmark, PracticeFlowEditor, renderPracticeMath, splitPracticeEquation } from './practice-flow-editor';
import './practice-workspace.css';

const practiceTaskTypeLabels = {
  equation: 'Уравнение',
  coordinate: 'Координата',
  comparison: 'Сравнение чисел',
  movement: 'Перемещение',
  distance: 'Расстояние',
  inequality: 'Неравенство',
  wordProblem: 'Текстовая задача',
  diagram: 'Задание по рисунку',
} as const;
const practiceTaskTypesByCode = new Map<string, keyof typeof practiceTaskTypeLabels>([
  ['g6_linear_one_01', 'equation'],
  ['g6_linear_paren_01', 'equation'],
  ['g6_linear_one_03', 'equation'],
  ['g6_balance_03', 'equation'],
  ['g6_line_01', 'coordinate'],
  ['g6_negative_02', 'comparison'],
  ['g6_line_02', 'movement'],
  ['g6_line_05', 'distance'],
]);

export function exerciseAnchor(id: string) {
  return 'practice-exercise-' + id;
}

function usePracticeCompletion(exercise: PublicExercise, owner: string, onSessionChange: () => void, active: boolean, training = false) {
  const [completed, setCompleted] = useState<PilotStatus | null>(exercise.pilot_status ?? null);
  const completionRequest = useRef<AbortController | null>(null);
  const versionId = exercise.exercise_version.id;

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
    if (training || !active) return;
    async function readCompletion() {
      completionRequest.current?.abort();
      const controller = new AbortController();
      completionRequest.current = controller;
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(25_000)]);
      try {
        const response = await safeRead('/api/v1/practice/' + encodeURIComponent(versionId) + '/submitted/completion/', {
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
  }, [versionId, owner, exercise.pilot_status, training, active]);

  return { completed, acceptStatus, sessionChanged };
}

export type DiagnosticStep = {
  training?:boolean;
  readOnly?:boolean;
  plan?: {size:number; name:string; locked:boolean; previous:('independent'|'assisted'|'wrong'|'revealed'|'help')[]};
  token:string; position:number; onBusy:(busy:boolean)=>void};

function PracticeWorkspaceTask({ diagnostic, exercise, owner, active, highlightEquation, onSessionChange, onStatus }: {
  diagnostic?: DiagnosticStep | undefined; exercise: PublicExercise; owner: string; active: boolean; highlightEquation: boolean;
  onSessionChange: () => void; onStatus: (id: string, status: PilotStatus | null) => void;
}) {
  const { completed, acceptStatus, sessionChanged } = usePracticeCompletion(exercise, owner, onSessionChange, active, diagnostic?.training);
  const id = exerciseAnchor(exercise.id);
  const reportStatus = useEffectEvent((status: PilotStatus | null) => onStatus(exercise.id, status));
  useEffect(() => reportStatus(completed), [completed]);
  const equation = highlightEquation ? splitPracticeEquation(exercise.statement) : null;

  return <section className="practice-workspace-task practice-flow-card" data-practice-retry=""
    id={id} aria-labelledby={id + '-statement'} hidden={!active} inert={!active} tabIndex={-1}>
    <div className="practice-workspace-task-content">
      <header className="practice-workspace-prompt">
        <h3 id={id + '-statement'}>
          {equation ? <>
            {equation.before && <span className="practice-workspace-instruction">{renderPracticeMath(equation.before, true)}</span>}
            <span className="practice-workspace-expression">{renderPracticeMath(equation.expression)}
              {equation.punctuation && <span className="practice-workspace-punctuation">{equation.punctuation}</span>}
            </span>
            {equation.after && <span className="practice-workspace-instruction">{renderPracticeMath(equation.after, true)}</span>}
          </> : renderPracticeMath(exercise.statement, true)}
        </h3>
        {exercise.practice_card?.figure && <BankFigure figure={exercise.practice_card.figure}/>}
      </header>
      <PracticeFlowEditor exercise={exercise} owner={owner} open={active} emptyAnswerMessage="Введите ответ" trailingResultCheckmark
        diagnostic={diagnostic} onCompletion={acceptStatus} onSessionChange={sessionChanged}/>
    </div>
  </section>;
}

export function PracticeWorkspace({ exercises, owner, selected, choose, highlightEquation, onSessionChange, guided, diagnostic }: {
  guided?:boolean; diagnostic?:DiagnosticStep | undefined;
  exercises: PublicExercise[]; owner: string; selected: string | null; highlightEquation: boolean;
  choose: (id: string) => void; onSessionChange: () => void;
}) {
  const current = exercises.find(exercise => exercise.id === selected) ?? exercises[0];
  const plan = diagnostic?.plan;
  const [hasSwitched, setHasSwitched] = useState(false);
  const [statuses, setStatuses] = useState<Record<string, PilotStatus | null>>({});
  function updateStatus(id: string, status: PilotStatus | null) {
    setStatuses(previous => Object.hasOwn(previous, id) && previous[id] === status ? previous : { ...previous, [id]: status });
  }

  return <div className="practice-workspace" data-diagnostic={diagnostic && !diagnostic.training || undefined} data-task-transition={hasSwitched || undefined}>
    {(!diagnostic || diagnostic.training) && <div className="practice-workspace-picker" role="group" aria-labelledby="practice-workspace-picker-title">
      <p className="practice-workspace-picker-title" id="practice-workspace-picker-title">Задания</p>
      {exercises.map((exercise, index) => {
        const status = Object.hasOwn(statuses, exercise.id) ? statuses[exercise.id] : exercise.pilot_status;
        const taskType = practiceTaskTypesByCode.get(exercise.code);
        const title = exercise.practice_card?.title ?? (taskType ? practiceTaskTypeLabels[taskType] : 'Задание');
        const numberedTitle = `${plan ? index + 1 : diagnostic?.position ?? index + 1}. ${plan?.name ?? title}`;
        const taskId = exerciseAnchor(exercise.id);
        const completionId = taskId + '-picker-completion';
        const recorded = plan?.previous[index];
        const outcome = recorded ?? status;
        const assisted = outcome === 'assisted' || outcome === 'help' || outcome === 'revealed';
        const completionLabel = outcome === 'assisted' ? 'Выполнено после раскрытия'
          : outcome === 'help' ? 'С подсказкой' : outcome === 'revealed' ? 'Ответ раскрыт'
          : outcome === 'wrong' ? 'Неверно' : outcome === 'independent' ? 'Выполнено' : null;
        return <button type="button" className="practice-workspace-choice" key={exercise.exercise_version.id}
          disabled={plan?.locked} aria-pressed={exercise === current} aria-controls={taskId}
          aria-label={numberedTitle} aria-describedby={completionLabel ? completionId : undefined}
          onClick={() => {
            if (exercise !== current) setHasSwitched(true);
            choose(exercise.id);
          }}>
          <span className="practice-workspace-choice-title" aria-hidden="true">{numberedTitle}</span>
          {completionLabel && <span id={completionId} className="practice-workspace-completion"
            data-wrong={outcome==='wrong' || undefined} data-assisted={assisted || undefined}>
            {outcome !== 'wrong' && outcome !== 'revealed' && <PracticeCheckmark/>}{completionLabel}
          </span>}
        </button>;
      })}
      {plan && Array.from({length:plan.size-exercises.length},(_,offset)=>
        <button type="button" className="practice-workspace-choice" key={offset} disabled data-locked="">
          <span className="practice-workspace-choice-title">{exercises.length+offset+1}. {plan.name}</span>
          <span className="practice-workspace-completion">Откроется после предыдущего</span>
        </button>)}
    </div>}
    {exercises.map(exercise => <PracticeWorkspaceTask key={exercise.exercise_version.id}
      diagnostic={plan && diagnostic ? {...diagnostic,readOnly:exercise!==exercises.at(-1)} : diagnostic}
      exercise={exercise} owner={owner} active={exercise === current} highlightEquation={highlightEquation} onSessionChange={onSessionChange} onStatus={updateStatus}/>)}
    {!guided && current && !['assisted','independent'].includes(current.pilot_status ?? '')
      && ['assisted','independent'].includes(statuses[current.id] ?? '') &&
      <LessonOffer key={current.id} owner={owner} vid={current.exercise_version.id}/>}
  </div>;
}
