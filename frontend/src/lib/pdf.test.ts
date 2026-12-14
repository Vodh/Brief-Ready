import { describe, expect, it } from "vitest";

import SAMPLE_BRIEF from "../test/sample-brief.md?raw";
import { buildPdf, layout, runs, textWidth, toWinAnsi, wrap } from "./pdf";

const SAMPLE = `# Project brief (draft)

> **Note:** saved demo responses.

## Summary

| Topic | What is agreed |
|---|---|
| Budget & resources | ₹25,000 to ₹1,00,000 |
| Goal (main) | To be confirmed |

## Deliverables checklist

- [ ] Registration page
- [x] Leaderboard

1. **Clarify:** settle 3 questions.
   - Why it matters: “modern” is vague – ask.
`;

/** Every xref entry must point at the start of its "n 0 obj" line. */
function checkXref(pdf: string) {
  const start = Number(/startxref\n(\d+)\n%%EOF/.exec(pdf)?.[1]);
  expect(pdf.slice(start, start + 4)).toBe("xref");
  const entries = pdf.slice(start).split("\n").slice(3);
  let n = 1;
  for (const e of entries) {
    if (!/^\d{10} 00000 n $/.test(e)) break;
    const at = Number(e.slice(0, 10));
    expect(pdf.slice(at, at + `${n} 0 obj`.length)).toBe(`${n} 0 obj`);
    n += 1;
  }
  expect(n).toBeGreaterThan(6);
}

describe("brief PDF", () => {
  it("is a valid, ASCII-only PDF file with correct offsets", () => {
    const pdf = buildPdf(SAMPLE);
    expect(pdf.startsWith("%PDF-1.4\n")).toBe(true);
    expect(pdf.trimEnd().endsWith("%%EOF")).toBe(true);
    expect([...pdf].every((c) => c.charCodeAt(0) < 127)).toBe(true);
    checkXref(pdf);
    for (const len of pdf.matchAll(/<< \/Length (\d+) >>\nstream\n/g)) {
      const from = (len.index ?? 0) + len[0].length;
      expect(pdf.slice(from + Number(len[1]), from + Number(len[1]) + 10)).toBe("\nendstream");
    }
  });

  it("keeps the text: rupees as Rs., brackets escaped, curly quotes in the font's encoding", () => {
    const pdf = buildPdf(SAMPLE);
    expect(pdf).toContain("(Rs.25,000 to Rs.1,00,000)");
    expect(pdf).toContain("Goal \\(main\\)");
    expect(pdf).toContain("\\223modern\\224"); // “modern” in WinAnsi
    expect(pdf).toContain("/F2 13.5 Tf (Summary)");
    expect(toWinAnsi("mobile‑friendly ✓ 日本")).toBe("mobile-friendly  ??");
  });

  it("breaks long briefs over pages, numbered, and never writes below the margin", () => {
    const long = `# Brief\n\n${Array.from({ length: 120 }, (_, i) => `- Item ${i + 1}: ${"word ".repeat(30)}`).join("\n")}`;
    const pages = layout(long);
    expect(pages.length).toBeGreaterThan(3);
    expect(pages[0]).toContain(`(Page 1 of ${pages.length})`);
    for (const p of pages)
      for (const m of p.matchAll(/ ([\d.]+) Td /g)) expect(Number(m[1])).toBeGreaterThanOrEqual(48);
  });

  it("wraps lines to the width and splits words longer than a line", () => {
    const lines = wrap(runs("aaaa ".repeat(40) + "x".repeat(200)), 200, 10);
    for (const line of lines)
      expect(line.reduce((w, r) => w + textWidth(r.text, r.font, 10), 0)).toBeLessThanOrEqual(200);
    expect(runs("a **b** *c* `d`").map((r) => r.font)).toEqual([
      "F1",
      "F2",
      "F1",
      "F3",
      "F1",
      "F4",
    ]);
  });

  it("lays out the real brief template output", () => {
    const pdf = buildPdf(SAMPLE_BRIEF);
    checkXref(pdf);
    expect(pdf).toContain("(Remaining questions for the client)");
  });
});
