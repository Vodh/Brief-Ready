import { SESSION } from "../test/fixtures";
import type { Question } from "../types";
import { groupQuestions, questionGroup, suggestionAnswer } from "./questions";

const q = SESSION.questions[0]!;
const byId = new Map(SESSION.requirements.map((r) => [r.id, r]));
const idOf = (status: string) => SESSION.requirements.find((r) => r.status === status)!.id;

describe("questionGroup", () => {
  it("uses the most serious status among the linked items", () => {
    expect(questionGroup({ ...q, linked_requirements: [] }, byId)).toBe("missing");
    expect(questionGroup({ ...q, linked_requirements: [idOf("confirmed")] }, byId)).toBe(
      "confirmed",
    );
    expect(
      questionGroup({ ...q, linked_requirements: [idOf("confirmed"), idOf("unclear")] }, byId),
    ).toBe("unclear");
    expect(
      questionGroup({ ...q, linked_requirements: [idOf("unclear"), idOf("missing")] }, byId),
    ).toBe("missing");
  });
});

describe("groupQuestions", () => {
  it("orders groups Missing, Unclear, Confirmed and sorts by priority", () => {
    const g = groupQuestions(SESSION.questions, SESSION.requirements);
    const order = ["missing", "unclear", "confirmed"];
    const seen = g.groups.map((x) => x.status);
    expect([...seen].sort((a, b) => order.indexOf(a) - order.indexOf(b))).toEqual(seen);
    for (const grp of g.groups) {
      const p = grp.questions.map((x) => x.priority ?? 0);
      expect([...p].sort((a, b) => b - a)).toEqual(p);
    }
    expect(g.openCount).toBe(g.groups.reduce((n, x) => n + x.questions.length, 0));
  });

  it("keeps deferred questions open and lists answered and hidden ones apart", () => {
    const qs: Question[] = [
      { ...q, id: "A", state: "deferred" },
      { ...q, id: "B", state: "answered" },
      { ...q, id: "C", state: "hidden" },
    ];
    const g = groupQuestions(qs, SESSION.requirements);
    expect(g.openCount).toBe(1);
    expect(g.answered.map((x) => x.id)).toEqual(["B"]);
    expect(g.skipped.map((x) => x.id)).toEqual(["C"]);
  });
});

describe("suggestionAnswer", () => {
  it("turns a suggestion into a typed answer, or nothing when it can't be used", () => {
    const mc = { ...q, type: "multiple_choice" as const, options: ["Online", "In person"] };
    expect(suggestionAnswer({ ...mc, suggested_answer: "In person" })).toEqual({
      value: "In person",
    });
    expect(suggestionAnswer({ ...mc, suggested_answer: "Cash" })).toBeNull();
    expect(suggestionAnswer({ ...q, type: "yes_no", suggested_answer: "No" })).toEqual({
      value: false,
    });
    expect(suggestionAnswer({ ...q, type: "number", suggested_answer: "2" })).toEqual({ value: 2 });
    expect(suggestionAnswer({ ...q, type: "text", suggested_answer: null })).toBeNull();
  });
});
