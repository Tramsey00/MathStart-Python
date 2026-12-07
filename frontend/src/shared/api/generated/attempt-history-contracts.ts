// Generated from the attempt history DTO addendum.
export type paths = Record<string, never>;
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        AttemptHistoryItem: {
            /** Format: uuid */
            id: string;
            exercise_version: components["schemas"]["ExerciseVersionIdentity"];
            statement: string;
            /** @enum {unknown} */
            state: "STARTED" | "SUBMITTED" | "COMPLETED" | "REVIEWED" | "ABANDONED";
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            submitted_at: string | null;
            /** Format: date-time */
            completed_at: string | null;
            result: components["schemas"]["AssessmentResult"] | null;
            eligibility: components["schemas"]["Eligibility"] | null;
            hint_recorded: boolean;
            solution_revealed: boolean;
        };
        AttemptHistoryResponse: {
            data: components["schemas"]["AttemptHistoryItem"][];
            meta: {
                /** Format: uuid */
                request_id: string;
                /** @constant */
                version: "http-v1";
                pagination: components["schemas"]["Pagination"];
            };
        };
        ExerciseVersionIdentity: {
            /** Format: uuid */
            id: string;
            /** Format: uuid */
            exercise_id: string;
            version: number;
            contract_version: number;
            /** @enum {string} */
            status: "PUBLISHED" | "ARCHIVED";
        };
        AssessmentResult: {
            /** @enum {string} */
            outcome: "CORRECT" | "WRONG" | "UNSUPPORTED" | "INDETERMINATE";
            safe_feedback: string;
            first_error_step_id: string | null;
            misconception_code: string | null;
            /** @enum {string} */
            service_state: "NORMAL" | "DEGRADED";
            positive_credit_awarded: boolean;
        };
        Eligibility: {
            independent: boolean;
            positive_credit_eligible: boolean;
            /** @enum {string} */
            reason: "ELIGIBLE" | "HINT_EXPOSURE" | "REVEAL_EXPOSURE" | "ALREADY_CREDITED" | "UNSUPPORTED_INPUT" | "NOT_CORRECT" | "SELF_CHECK" | "PENDING";
        };
        Pagination: {
            next_cursor: string | null;
            page_size: number;
            has_more: boolean;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export type operations = Record<string, never>;
