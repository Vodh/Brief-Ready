// Pure helpers that mirror server rules so the UI can explain them up front. The server
// still enforces every rule; these only decide what to show.

import { REVIEW_LABEL } from "./labels";
import type { Decision, Question, RequirementRecord } from "../types";

/** Mirrors E10 sign_off_of: an item in an open conflict is not signed off, whatever its review
 *  state says. The Semantic Lock keeps it out of "Must implement" until the conflict is settled. */
export function signOff(r: RequirementRecord): { label: string; conflict: boolean } {
  if (r.flags.includes("conflict") && r.review_state !== "rejected")
    return { label: "Conflict: needs a decision", conflict: true };
  return { label: REVIEW_LABEL[r.review_state], conflict: false };
}

/** Mirrors E07 approve: evidence is a validated quote or a client answer. */
export function approveBlocker(r: RequirementRecord): string | null {
  if (r.review_state === "approved") return "Already approved.";
  const byAnswer = r.status === "confirmed" && r.source_type === "client_answer";
  if (!r.quote && !byAnswer) return "No evidence yet: answer its question or add a quote.";
  if (r.source_type === "ai_suggestion") return "AI suggestion: edit it and add a quote first.";
  if (r.flags.includes("conflict"))
    return "In a conflict: answer its question or reject the other item.";
  return null;
}

export function evidenceText(r: RequirementRecord): string {
  if (r.source_type === "client_answer" && r.linked_questions.length > 0) {
    return `Client answer to ${r.linked_questions.join(", ")}`;
  }
  if (r.quote) return `“${r.quote}”`;
  return r.status === "missing" ? "Not in the request" : "No verified quote";
}

export function answerText(q: Question): string {
  const a = q.answer;
  if (!a) return "";
  if (a.not_decided) return "Not decided yet";
  if (typeof a.value === "boolean") return a.value ? "Yes" : "No";
  return String(a.value ?? "");
}

/** Mirrors E07 revert: not a revert, not already reverted, and the latest on its target. */
export function canUndo(d: Decision, all: Decision[]): boolean {
  if (d.reverts) return false;
  const reverted = new Set(all.map((x) => x.reverts).filter(Boolean));
  if (reverted.has(d.id)) return false;
  const later = all.slice(all.indexOf(d) + 1);
  return !later.some((x) => x.target_id === d.target_id && !x.reverts && !reverted.has(x.id));
}

/** Mirrors e05.can_interpret: readings need the client's own words to read. */
export function canInterpret(r: RequirementRecord): boolean {
  if (r.review_state === "rejected" || r.quote === null) return false;
  return !(r.status === "confirmed" && r.review_state === "approved");
}
