// The guided flow: one thing at a time, in a sensible order.
//
// 1. Follow-ups first: an easier question about the answer just given, or a question that answer
//    opened, continues the conversation instead of jumping elsewhere.
// 2. Then open questions, most important first within each status. Missing and Unclear take
//    turns (Missing first), so the client's own vague words ("modern", "before our summer sale")
//    are clarified early instead of after every gap the request never mentions. Confirmed last.
// 3. A scenario card ("Picture this...") after every few questions keeps it concrete.
// 4. Anything put off ("Not sure yet", "Skip for now") comes back at the end.

import type { ProjectSession, Question, Scenario, Status } from "../types";
import { GROUP_ORDER, questionGroup } from "./questions";

export const SCENARIO_EVERY = 3;

export type Step =
  | { kind: "question"; id: string; q: Question; status: Status }
  | { kind: "scenario"; id: string; s: Scenario };

function byPriority(a: Question, b: Question): number {
  return (b.priority ?? 0) - (a.priority ?? 0) || a.id.localeCompare(b.id);
}

/** a1, b1, a2, b2, ... then whatever is left of the longer list. */
function alternate<T>(a: T[], b: T[]): T[] {
  const out: T[] = [];
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    out.push(...a.slice(i, i + 1), ...b.slice(i, i + 1));
  }
  return out;
}

export function buildSteps(
  session: ProjectSession,
  skipped: ReadonlySet<string> = new Set(),
): Step[] {
  const byId = new Map(session.requirements.map((r) => [r.id, r]));
  const asStep = (q: Question): Step => ({
    kind: "question",
    id: q.id,
    q,
    status: questionGroup(q, byId),
  });
  const open = session.questions.filter((q) => q.state === "open" && !skipped.has(q.id));
  const followUps = open
    .filter((q) => q.parent_question_id)
    .sort((a, b) => a.id.localeCompare(b.id));
  const main = open.filter((q) => !q.parent_question_id);
  const inGroup = (status: Status) =>
    main.filter((q) => questionGroup(q, byId) === status).sort(byPriority);
  // The flow shows the first step and rebuilds this list after every answer or skip, so whose
  // turn it is comes from how many questions are already handled: even → Missing, odd → Unclear.
  const handled = session.questions.filter(
    (q) =>
      !q.parent_question_id &&
      (q.state === "answered" ||
        q.state === "deferred" ||
        (q.state === "open" && skipped.has(q.id))),
  ).length;
  const [first, second] =
    handled % 2 === 0
      ? [inGroup("missing"), inGroup("unclear")]
      : [inGroup("unclear"), inGroup("missing")];
  const rest = [
    ...alternate(first, second),
    ...GROUP_ORDER.filter((g) => g !== "missing" && g !== "unclear").flatMap(inGroup),
  ];
  const later = session.questions
    .filter((q) => q.state === "deferred" || (q.state === "open" && skipped.has(q.id)))
    .sort(byPriority);
  const scenarios = session.scenarios.filter((s) => !s.chosen_response_id);
  const freshScenarios = scenarios.filter((s) => !skipped.has(s.id));
  const laterScenarios = scenarios.filter((s) => skipped.has(s.id));

  const steps: Step[] = followUps.map(asStep);
  let sinceScenario = 0;
  for (const q of rest) {
    steps.push(asStep(q));
    sinceScenario += 1;
    if (sinceScenario === SCENARIO_EVERY && freshScenarios.length) {
      const s = freshScenarios.shift();
      if (s) steps.push({ kind: "scenario", id: s.id, s });
      sinceScenario = 0;
    }
  }
  for (const s of freshScenarios) steps.push({ kind: "scenario", id: s.id, s });
  for (const q of later) steps.push(asStep(q));
  for (const s of laterScenarios) steps.push({ kind: "scenario", id: s.id, s });
  return steps;
}

export interface Progress {
  done: number;
  total: number;
}

/** Answered questions and chosen scenarios, out of everything still in play. */
export function progress(session: ProjectSession): Progress {
  const inPlay = session.questions.filter((q) =>
    ["open", "deferred", "answered"].includes(q.state),
  );
  const answered = inPlay.filter((q) => q.state === "answered").length;
  const chosen = session.scenarios.filter((s) => s.chosen_response_id).length;
  return { done: answered + chosen, total: inPlay.length + session.scenarios.length };
}

/** The chain of easier follow-ups above a question: its parent's answer is what it clarifies. */
export function clarifies(session: ProjectSession, q: Question): Question | null {
  if (!q.follow_up_round || !q.parent_question_id) return null;
  return session.questions.find((x) => x.id === q.parent_question_id) ?? null;
}
