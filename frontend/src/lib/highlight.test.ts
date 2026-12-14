import { SESSION } from "../test/fixtures";
import { segments } from "./highlight";

describe("segments", () => {
  it("reassembles the original text exactly", () => {
    const parts = segments(SESSION.original_text, SESSION.requirements);
    expect(parts.map((p) => p.text).join("")).toBe(SESSION.original_text);
  });

  it("highlights every quoted item at its exact span", () => {
    const parts = segments(SESSION.original_text, SESSION.requirements);
    for (const r of SESSION.requirements.filter((x) => x.span)) {
      const covered = parts
        .filter((p) => p.itemIds.includes(r.id))
        .map((p) => p.text)
        .join("");
      expect(covered).toBe(r.quote);
    }
  });

  it("marks overlaps with the least settled status and skips rejected items", () => {
    const base = SESSION.requirements[0]!;
    const items = [
      {
        ...base,
        id: "REQ-001",
        status: "confirmed" as const,
        span: [0, 5] as [number, number],
        quote: "Hi! W",
      },
      {
        ...base,
        id: "REQ-002",
        status: "unclear" as const,
        span: [3, 8] as [number, number],
        quote: " We'r",
      },
      {
        ...base,
        id: "REQ-003",
        review_state: "rejected" as const,
        span: [0, 8] as [number, number],
        quote: "Hi! We'r",
      },
    ];
    const parts = segments("Hi! We're here", items);
    expect(parts.map((p) => [p.text, p.status])).toEqual([
      ["Hi!", "confirmed"],
      [" W", "unclear"],
      ["e'r", "unclear"],
      ["e here", null],
    ]);
  });
});
