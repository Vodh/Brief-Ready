// Mirrors backend/app/models/*.py (JSON shapes as the API returns them). Keep in sync.
// Datetimes arrive as ISO strings. Tuples arrive as 2-element arrays.

import type {
  Actor,
  Category,
  DecisionAction,
  LockCategory,
  OrchestratorState,
  QuestionState,
  QuestionType,
  ReviewState,
  SourceType,
  Status,
} from "./enums";

export interface ChangeEvent {
  timestamp: string;
  actor: Actor;
  action: string;
  source_type: SourceType;
  field: string | null;
  before: string | null;
  after: string | null;
  note: string | null;
}

export interface RequirementRecord {
  id: string; // "REQ-001"
  text: string;
  category: Category;
  status: Status;
  source_type: SourceType;
  quote: string | null; // exact slice of the original; null for missing
  span: [number, number] | null; // offsets into the ORIGINAL text
  decision_area: string;
  open_detail: string | null;
  review_state: ReviewState;
  flags: string[];
  linked_questions: string[];
  history: ChangeEvent[];
}

export type AnswerValue = string | number | boolean | null;

export interface Answer {
  value: AnswerValue;
  not_decided: boolean;
  custom: boolean;
  source_type: SourceType;
  answered_at: string;
}

export interface Question {
  id: string; // "Q-001"
  text: string;
  type: QuestionType;
  options: string[];
  linked_requirements: string[];
  decision_area: string | null;
  decision_key: string | null; // key in knowledge/dependency_map.yaml
  /** Plain-language "why this matters". */
  explanation: string | null;
  /** Beginner-friendly default. An AI suggestion: it is an answer only once the user picks it. */
  suggested_answer: string | null;
  /** The request's own words the suggestion rests on (an exact slice, checked on the server). */
  suggestion_basis: string | null;
  /** One line per answer (option, or "Yes"/"No") on what it gives and costs. Suggestions only. */
  option_notes: Record<string, string>;
  source_type: SourceType;
  parent_question_id: string | null;
  /** 1-3 for an easier follow-up to a vague answer; 0 otherwise. */
  follow_up_round: number;
  /** A yes/no follow-up that offers one concrete answer: "Yes" means this value. */
  proposes: string | null;
  impact: number; // 1-5
  risk: number; // 1-5
  effort: number; // 1-5
  dependents_count: number;
  priority: number | null;
  state: QuestionState;
  hidden_reason: string | null;
  answer: Answer | null;
  history: ChangeEvent[];
}

export interface Decision {
  id: string; // "DEC-001"
  action: DecisionAction;
  target_id: string;
  actor: Actor;
  source_type: SourceType;
  timestamp: string;
  before: string | null;
  after: string | null;
  note: string | null;
  reverts: string | null;
}

export interface Conflict {
  id: string; // "CNF-001"
  item_ids: string[];
  description: string;
  resolved: boolean;
  resolution_decision_id: string | null;
}

export interface InterpretationOption {
  id: string;
  label: string;
  description: string;
  consequences: string[];
  follow_up: string | null; // asked if this reading is chosen
}

export interface Interpretation {
  requirement_id: string;
  options: InterpretationOption[];
  chosen_option_id: string | null;
  source_type: SourceType;
}

export interface ScenarioResponse {
  id: string;
  label: string;
  rule: string;
  follow_up: string | null;
}

export interface Scenario {
  id: string; // "SCN-001"
  origin: "bank" | "llm";
  bank_key: string | null;
  title: string;
  situation: string;
  responses: ScenarioResponse[];
  linked_requirements: string[];
  decision_area: string | null;
  chosen_response_id: string | null;
  source_type: SourceType;
}

export interface LockEntry {
  item_id: string;
  text: string;
  category: LockCategory;
  reason: string;
}

export interface SemanticLock {
  must_implement: LockEntry[];
  must_not_implement: LockEntry[];
  must_not_decide_without_approval: LockEntry[];
}

export interface ProjectSession {
  session_id: string;
  original_text: string; // immutable
  analysis_text: string;
  state: OrchestratorState;
  requirements: RequirementRecord[];
  questions: Question[];
  decisions: Decision[];
  interpretations: Interpretation[];
  scenarios: Scenario[];
  conflicts: Conflict[];
  lock: SemanticLock | null;
  created_at: string;
  prompt_versions: Record<string, string>;
  model_used: string | null;
  used_saved_responses: boolean; // show the "saved responses" label when true
  notices: string[];
}
