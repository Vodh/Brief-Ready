// Plain-language labels. Status is always shown as text (never colour alone).

import type { QuestionState, ReviewState, SourceType, Status } from "../types";

export const STATUS_LABEL: Record<Status, string> = {
  confirmed: "Confirmed",
  unclear: "Unclear",
  missing: "Missing",
};

export const STATUS_ICON: Record<Status, string> = { confirmed: "✓", unclear: "?", missing: "○" };

export const STATUS_STYLE: Record<Status, string> = {
  confirmed: "bg-emerald-50 text-emerald-900 ring-emerald-600/30",
  unclear: "bg-amber-50 text-amber-900 ring-amber-600/40",
  missing: "bg-rose-50 text-rose-900 ring-rose-600/30",
};

export const MARK_STYLE: Record<Status, string> = {
  confirmed: "bg-emerald-100 decoration-emerald-700",
  unclear: "bg-amber-100 decoration-amber-700 decoration-wavy",
  missing: "bg-rose-100 decoration-rose-700",
};

export const SOURCE_LABEL: Record<SourceType, string> = {
  client_quote: "Client's words",
  client_answer: "Client answer",
  user_edit: "Your edit",
  ai_suggestion: "AI suggestion",
};

// Your sign-off, kept apart from the status (what the request says): an item can be
// Confirmed by the request and still not be signed off by you.
export const REVIEW_LABEL: Record<ReviewState, string> = {
  pending: "Not signed off yet",
  approved: "Approved",
  rejected: "Rejected",
  deferred: "Decide later",
  review_needed: "Needs review",
};

export const QUESTION_STATE_LABEL: Record<QuestionState, string> = {
  open: "Open",
  answered: "Answered",
  deferred: "Deferred",
  hidden: "Not needed",
  removed: "Removed",
};

export const FLAG_LABEL: Record<string, string> = {
  vague: "Vague wording",
  conflict: "Conflict",
  impact_review: "Re-check: a linked answer changed",
  launch_risk: "Launch risk",
  unverified_quote: "Quote not found in request",
  area_guessed: "Area guessed",
  injection_suspect: "Looks like an instruction to the AI",
};

/** "budget_and_resources" -> "Budget and resources" */
export function humanize(key: string | null | undefined): string {
  if (!key) return "";
  const s = key.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function flagLabel(flag: string): string {
  return FLAG_LABEL[flag] ?? humanize(flag);
}
