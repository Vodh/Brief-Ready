// Grouping questions for the beginner flow: Missing, Unclear, then Confirmed.
// A question belongs to the most serious status among the items it settles. Questions tied only
// to a decision area (no item) count as Missing: the request says nothing about them.

import type { AnswerBody, Question, RequirementRecord, Status } from "../types";

export const GROUP_ORDER: Status[] = ["missing", "unclear", "confirmed"];

export const GROUP_COPY: Record<Status, { title: string; description: string }> = {
  missing: {
    title: "Missing",
    description: "The request doesn't mention these yet.",
  },
  unclear: {
    title: "Unclear",
    description: "The request mentions these, but not clearly enough to build.",
  },
  confirmed: {
    title: "Confirmed",
    description: "The request already says this. Just a quick check.",
  },
};

const OPEN_STATES = new Set(["open", "deferred"]);

export function questionGroup(q: Question, byId: Map<string, RequirementRecord>): Status {
  const statuses = q.linked_requirements
    .map((id) => byId.get(id)?.status)
    .filter((s): s is Status => s !== undefined);
  if (statuses.length === 0 || statuses.includes("missing")) return "missing";
  if (statuses.includes("unclear")) return "unclear";
  return "confirmed";
}

export interface GroupedQuestions {
  groups: { status: Status; questions: Question[] }[];
  answered: Question[];
  skipped: Question[]; // hidden by a decision (with a reason) or removed
  openCount: number;
}

/** Open questions grouped and ordered by priority (most important first). */
export function groupQuestions(
  questions: Question[],
  requirements: RequirementRecord[],
): GroupedQuestions {
  const byId = new Map(requirements.map((r) => [r.id, r]));
  const open = questions
    .filter((q) => OPEN_STATES.has(q.state))
    .sort((a, b) => (b.priority ?? 0) - (a.priority ?? 0));
  return {
    groups: GROUP_ORDER.map((status) => ({
      status,
      questions: open.filter((q) => questionGroup(q, byId) === status),
    })).filter((g) => g.questions.length > 0),
    answered: questions.filter((q) => q.state === "answered"),
    skipped: questions.filter((q) => q.state === "hidden" || q.state === "removed"),
    openCount: open.length,
  };
}

/** The answer to send when the user picks the suggested answer. Null if it can't be used. */
export function suggestionAnswer(q: Question): AnswerBody | null {
  const s = q.suggested_answer;
  if (!s) return null;
  switch (q.type) {
    case "multiple_choice":
      return q.options.includes(s) ? { value: s } : null;
    case "yes_no":
      return s === "Yes" || s === "No" ? { value: s === "Yes" } : null;
    case "number": {
      const n = Number(s);
      return Number.isFinite(n) ? { value: n } : null;
    }
    default:
      return { value: s };
  }
}
