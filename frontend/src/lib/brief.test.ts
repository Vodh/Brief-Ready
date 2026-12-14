import { typoHints } from "./brief";

describe("typoHints", () => {
  it("reads well-formed hints and ignores anything else", () => {
    const good = { question_id: "Q-001", word: "clasic", suggestion: "classic" };
    expect(typoHints({ typo_hints: [good, { word: 1 }, null, "x"] })).toEqual([good]);
    expect(typoHints({})).toEqual([]);
    expect(typoHints(undefined)).toEqual([]);
  });
});
