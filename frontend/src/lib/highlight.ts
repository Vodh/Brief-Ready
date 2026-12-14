// Split the ORIGINAL request into segments for highlighting. Offsets come from the server, which
// validated them as exact slices (evidence contract rule 1). The text itself is never changed.

import type { RequirementRecord, Status } from "../types";

export interface Segment {
  start: number;
  end: number;
  text: string;
  itemIds: string[]; // requirements whose quote covers this segment (may overlap)
  status: Status | null; // the least settled status among them: unclear > missing > confirmed
}

const RANK: Record<Status, number> = { unclear: 3, missing: 2, confirmed: 1 };

export function segments(original: string, items: RequirementRecord[]): Segment[] {
  const spans = items
    .flatMap((r) =>
      r.span && r.review_state !== "rejected"
        ? [{ id: r.id, status: r.status, start: r.span[0], end: r.span[1] }]
        : [],
    )
    .filter((s) => s.start >= 0 && s.end <= original.length && s.start < s.end);

  const cuts = new Set<number>([0, original.length]);
  for (const s of spans) {
    cuts.add(s.start);
    cuts.add(s.end);
  }
  const points = [...cuts].sort((a, b) => a - b);

  const out: Segment[] = [];
  for (const [i, start] of points.entries()) {
    const end = points[i + 1];
    if (end === undefined) break;
    const covering = spans.filter((s) => s.start <= start && s.end >= end);
    const status = covering.reduce<Status | null>(
      (worst, s) => (worst === null || RANK[s.status] > RANK[worst] ? s.status : worst),
      null,
    );
    out.push({
      start,
      end,
      text: original.slice(start, end),
      itemIds: covering.map((s) => s.id),
      status,
    });
  }
  return out;
}
