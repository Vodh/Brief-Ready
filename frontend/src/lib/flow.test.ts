import { SESSION } from "../test/fixtures";
import type { ProjectSession, Question, Scenario } from "../types";
import { buildSteps, progress, SCENARIO_EVERY } from "./flow";

const scenario = (id: string, chosen: string | null = null): Scenario => ({
  id,
  origin: "bank",
  bank_key: null,
  title: `Scenario ${id}`,
  situation: "Two customers want the last cake.",
  responses: [
    { id: "r1", label: "First come", rule: "First paid order wins.", follow_up: null },
    { id: "r2", label: "Call both", rule: "Owner decides.", follow_up: null },
  ],
  linked_requirements: [],
  decision_area: null,
  chosen_response_id: chosen,
  source_type: "ai_suggestion",
});

function withQuestions(qs: Question[], scenarios: Scenario[] = []): ProjectSession {
  return { ...SESSION, questions: qs, scenarios };
}

const open = SESSION.questions.filter((q) => q.state === "open");

describe("buildSteps", () => {
  it("puts follow-ups to the last answer first", () => {
    const follow: Question = {
      ...open[3]!,
      id: "Q-099",
      parent_question_id: open[0]!.id,
      follow_up_round: 1,
      priority: 0,
    };
    const steps = buildSteps(withQuestions([...open, follow]));
    expect(steps[0]!.id).toBe("Q-099");
  });

  it("lets Missing and Unclear take turns, so the client's vague words come up early", () => {
    // Live review (2026-12-12): with 19 Missing questions first, "It should look modern" was
    // asked at step 20 of 20.
    const missingReq = SESSION.requirements.find((r) => r.status === "missing")!;
    const unclearReqs = SESSION.requirements.filter((r) => r.status === "unclear");
    const confirmedReq = SESSION.requirements.find((r) => r.status === "confirmed")!;
    const q = (id: string, link: string, priority: number): Question => ({
      ...open[0]!,
      id,
      linked_requirements: [link],
      parent_question_id: null,
      priority,
    });
    const missing = Array.from({ length: 19 }, (_, i) => q(`Q-${100 + i}`, missingReq.id, 90 - i));
    const style = q("Q-200", unclearReqs[0]!.id, 2); // lowest priority of all
    const date = q("Q-201", unclearReqs[1]!.id, 8);
    const confirmed = q("Q-300", confirmedReq.id, 99);
    const ids = buildSteps(withQuestions([...missing, style, date, confirmed])).map((s) => s.id);
    expect(ids.slice(0, 4)).toEqual(["Q-100", "Q-201", "Q-101", "Q-200"]);
    expect(ids.at(-1)).toBe("Q-300"); // Confirmed checks still come last
    expect(ids).toHaveLength(22); // nothing dropped

    // The flow shows the first step and rebuilds after each action, so walk it the same way:
    // answering, or pressing "Not sure yet", must still reach the style question early.
    for (const action of ["answered", "deferred"] as const) {
      let qs = [...missing, style, date, confirmed];
      const order: string[] = [];
      for (let i = 0; i < qs.length; i++) {
        const next = buildSteps(withQuestions(qs)).find((s) => s.kind === "question");
        if (!next) break;
        order.push(next.id);
        qs = qs.map((x) => (x.id === next.id ? { ...x, state: action } : x));
      }
      expect(order.slice(0, 4)).toEqual(["Q-100", "Q-201", "Q-101", "Q-200"]);
      expect(order).toHaveLength(22);
    }
  });

  it("slots a scenario in after every few questions, and none that are already chosen", () => {
    const steps = buildSteps(
      withQuestions(open, [scenario("SCN-001"), scenario("SCN-002", "r1"), scenario("SCN-003")]),
    );
    const kinds = steps.map((s) => s.kind);
    expect(kinds[SCENARIO_EVERY]).toBe("scenario");
    expect(steps.filter((s) => s.kind === "scenario").map((s) => s.id)).toEqual([
      "SCN-001",
      "SCN-003",
    ]);
  });

  it("sends skipped and 'not sure yet' items to the end", () => {
    const deferred = { ...open[0]!, state: "deferred" as const };
    const steps = buildSteps(withQuestions([deferred, ...open.slice(1)]), new Set([open[1]!.id]));
    expect(steps.at(-1)!.id === deferred.id || steps.at(-1)!.id === open[1]!.id).toBe(true);
    expect(steps.slice(-2).map((s) => s.id)).toEqual(
      expect.arrayContaining([deferred.id, open[1]!.id]),
    );
  });
});

describe("progress", () => {
  it("counts answered questions and chosen scenarios", () => {
    const answered = { ...open[0]!, state: "answered" as const };
    const p = progress(withQuestions([answered, ...open.slice(1)], [scenario("SCN-001", "r1")]));
    expect(p).toEqual({ done: 2, total: open.length + 1 });
  });
});
