import validate from "../api/generated/PublicExerciseDTO.mjs";
import type { components } from "../api/generated/openapi";
import { isJsonTree } from "../api/json-boundary";
export type PilotStatus = "new" | "started" | "independent" | "assisted";
export type PracticeFigure = {alt: string; svg: string};
export type AnswerForm = "INTEGER" | "FRACTION" | "REDUCED" | "PAIR" | "RADICAL" | "ROOTS" | "INTERVAL" | "UNION";
export type PublicExercise = { pilot_status?: PilotStatus; practice_card?: {title: string; figure?: PracticeFigure} } & components["schemas"]["PublicExerciseDTO"] & (
  | { practice_flow?: never; practice_kind?: never; answer_form?: never }
  | { practice_flow: "answer-first-v2" | "answer-first-retry-v1"; practice_kind: "ANSWER_ONLY" | "ANSWER_AND_SOLUTION"; answer_form: AnswerForm }
);
export function isRetryPractice(exercise: { practice_flow?: unknown; version?: number }) {
  return exercise.practice_flow === "answer-first-retry-v1"
    || (exercise.practice_flow === "answer-first-v2" && (exercise.version ?? 0) >= 4);
}

export type FoundationSlot = "self-check" | "final-answer" | "ordered-steps" | "structured-solution" | "unsupported";
const slots = { SELF_CHECK: "self-check", FINAL_ANSWER: "final-answer",
  STEP_BY_STEP: "ordered-steps", STRUCTURED_SOLUTION: "structured-solution" } as const;

export function isPublicExercise(value: unknown): value is PublicExercise {
  try {
    if (!isJsonTree(value) || !value || typeof value !== "object" || Array.isArray(value)) return false;
    const { practice_flow, practice_kind, answer_form, pilot_status, practice_card, ...base } = value as Record<string, unknown>;
    const hasPracticeFlow = ["practice_flow", "practice_kind", "answer_form"].some(key => Object.hasOwn(value, key));
    if (hasPracticeFlow && ((practice_flow !== "answer-first-v2" && practice_flow !== "answer-first-retry-v1")
        || (practice_kind !== "ANSWER_ONLY" && practice_kind !== "ANSWER_AND_SOLUTION")
        || typeof answer_form !== "string"
        || !["INTEGER", "FRACTION", "REDUCED", "PAIR", "RADICAL", "ROOTS", "INTERVAL", "UNION"].includes(answer_form)
        || (answer_form !== "INTEGER" && practice_card === undefined) || base.interaction_mode !== "FINAL_ANSWER"
        || base.practice_policy !== undefined)) return false;
    if (practice_card !== undefined) {
      if (practice_flow !== "answer-first-retry-v1" || !practice_card || typeof practice_card !== "object"
          || !("title" in practice_card) || typeof practice_card.title !== "string"
          || Object.keys(practice_card).some(k => k !== "title" && k !== "figure")) return false;
      if ("figure" in practice_card) {
        const f = practice_card.figure;
        if (!f || typeof f !== "object" || Object.keys(f).length !== 2
            || !("alt" in f) || typeof f.alt !== "string" || !("svg" in f) || typeof f.svg !== "string"
            || f.svg.length > 32768 || !/^[A-Za-z0-9+/]+={0,2}$/.test(f.svg)) return false;
      }
    }
    if (pilot_status !== undefined && (!isRetryPractice({practice_flow, version: typeof base.version === "number" ? base.version : undefined})
        || !["new", "started", "independent", "assisted"].some(status => status === pilot_status))) return false;
    if (!validate(base)) return false;
    const e=value as PublicExercise;
    const version=e.exercise_version;
    return version.exercise_id===e.id && version.version===e.version
      && version.contract_version===e.version && e.contract_version===e.version
      && e.difficulty===({1:"easy",2:"easy",3:"medium",4:"hard"} as const)[e.difficulty_level];
  } catch { return false; }
}
export function dispatchExercise(value: unknown): FoundationSlot {
  if (!isPublicExercise(value)) return "unsupported";
  // No renderer, assessment, normalization, reveal or progress mutation.
  return slots[value.interaction_mode];
}
