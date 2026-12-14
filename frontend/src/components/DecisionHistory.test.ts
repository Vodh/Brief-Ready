import type { Decision } from "../types";
import { canUndo } from "../lib/review";

const d = (id: string, target: string, reverts: string | null = null): Decision => ({
  id,
  action: "approve",
  target_id: target,
  actor: "user",
  source_type: "user_edit",
  timestamp: "2026-12-06T00:00:00Z",
  before: null,
  after: null,
  note: null,
  reverts,
});

describe("canUndo", () => {
  it("allows only the latest live decision per target", () => {
    const all = [d("DEC-001", "REQ-001"), d("DEC-002", "REQ-001"), d("DEC-003", "REQ-002")];
    expect(all.map((x) => canUndo(x, all))).toEqual([false, true, true]);
  });

  it("never undoes a revert or an undone decision", () => {
    const all = [d("DEC-001", "REQ-001"), d("DEC-002", "REQ-001", "DEC-001")];
    expect(all.map((x) => canUndo(x, all))).toEqual([false, false]);
  });
});
