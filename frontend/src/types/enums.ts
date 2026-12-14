// Mirrors backend/app/models/enums.py — keep both in sync.

export const STATUSES = ["confirmed", "unclear", "missing"] as const;
export type Status = (typeof STATUSES)[number];

export const SOURCE_TYPES = [
  "client_quote",
  "client_answer",
  "user_edit",
  "ai_suggestion",
] as const;
export type SourceType = (typeof SOURCE_TYPES)[number];

export const REVIEW_STATES = [
  "pending",
  "approved",
  "rejected",
  "deferred",
  "review_needed",
] as const;
export type ReviewState = (typeof REVIEW_STATES)[number];

export const CATEGORIES = [
  "feature",
  "deliverable",
  "constraint",
  "deadline",
  "responsibility",
  "other",
] as const;
export type Category = (typeof CATEGORIES)[number];

export const QUESTION_TYPES = ["multiple_choice", "text", "number", "date", "yes_no"] as const;
export type QuestionType = (typeof QUESTION_TYPES)[number];

export const QUESTION_STATES = ["open", "answered", "deferred", "hidden", "removed"] as const;
export type QuestionState = (typeof QUESTION_STATES)[number];

export const DECISION_ACTIONS = ["approve", "reject", "edit", "defer", "answer"] as const;
export type DecisionAction = (typeof DECISION_ACTIONS)[number];

export const LOCK_CATEGORIES = [
  "must_implement",
  "must_not_implement",
  "must_not_decide_without_approval",
] as const;
export type LockCategory = (typeof LOCK_CATEGORIES)[number];

// RequirementRecord.flags is string[]; these are the known values.
export const KNOWN_FLAGS = [
  "vague",
  "conflict",
  "impact_review",
  "launch_risk",
  "injection_suspect",
] as const;
export type KnownFlag = (typeof KNOWN_FLAGS)[number];

export const ACTORS = ["user", "system", "llm"] as const;
export type Actor = (typeof ACTORS)[number];

export const ORCHESTRATOR_STATES = [
  "INPUT",
  "EXTRACT",
  "VALIDATE",
  "REGISTER",
  "CLARIFY",
  "HUMAN_REVIEW",
  "LOCK",
  "EXPORT",
] as const;
export type OrchestratorState = (typeof ORCHESTRATOR_STATES)[number];
