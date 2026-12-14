// The client's request exactly as pasted (immutable), with every validated quote highlighted.
// Selecting a highlight selects the matching requirement, and vice versa.

import { useMemo } from "react";

import { segments } from "../lib/highlight";
import { STATUS_LABEL } from "../lib/labels";
import type { RequirementRecord } from "../types";

// Highlight colours from the approved design (missing items are never highlighted).
const HL = {
  confirmed: { bg: "#DCFCE7", on: "#86EFAC", line: "#16A34A" },
  unclear: { bg: "#FEF3C7", on: "#FDE047", line: "#EAB308" },
  missing: { bg: "#FEE2E2", on: "#FECACA", line: "#DC2626" },
};

interface Props {
  original: string;
  requirements: RequirementRecord[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function OriginalRequestPanel({ original, requirements, selectedId, onSelect }: Props) {
  const parts = useMemo(() => segments(original, requirements), [original, requirements]);

  return (
    <section
      aria-labelledby="original-title"
      className="flex flex-col gap-3 rounded-[20px] border border-brand-line bg-white p-[22px]"
    >
      <div className="flex items-center justify-between gap-2">
        <h2
          id="original-title"
          className="m-0 text-[13px] tracking-[0.08em] text-slate-600 uppercase"
        >
          Original request
        </h2>
        <span className="inline-flex items-center gap-1.5 text-xs text-slate-600">
          <svg
            width="13"
            height="13"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            aria-hidden="true"
          >
            <rect x="5" y="11" width="14" height="10" rx="2" />
            <path d="M8 11V8a4 4 0 0 1 8 0v3" />
          </svg>
          Read-only
        </span>
      </div>
      <p className="m-0 text-xs text-slate-600">
        Exactly as pasted. Highlights are exact quotes checked by code: select one to see its
        evidence.
      </p>
      <p
        className="m-0 text-[15px] leading-[1.85] whitespace-pre-wrap text-slate-900"
        data-testid="original-text"
      >
        {parts.map((seg) => {
          const first = seg.itemIds[0];
          if (!seg.status || first === undefined) return <span key={seg.start}>{seg.text}</span>;
          const selected = selectedId !== null && seg.itemIds.includes(selectedId);
          const label = `${seg.itemIds.join(", ")}: ${STATUS_LABEL[seg.status]}`;
          const tone = HL[seg.status];
          return (
            <mark
              key={seg.start}
              className="br-hl cursor-pointer rounded-[3px] text-inherit"
              style={{
                background: selected ? tone.on : tone.bg,
                borderBottom: `2px solid ${tone.line}`,
                boxShadow: selected ? "0 0 0 3px rgba(214,40,57,0.55)" : "none",
              }}
              title={label}
            >
              <button
                type="button"
                className="cursor-pointer text-left"
                onClick={() => onSelect(first)}
                aria-label={`${seg.text} (${label})`}
                aria-pressed={selected}
              >
                {seg.text}
              </button>
            </mark>
          );
        })}
      </p>
      <p className="m-0 flex flex-wrap gap-3 text-xs text-slate-600" aria-label="Highlight legend">
        <span>
          <mark
            className="rounded-[3px] px-1 text-inherit"
            style={{ background: HL.confirmed.bg, borderBottom: `2px solid ${HL.confirmed.line}` }}
          >
            Confirmed
          </mark>
        </span>
        <span>
          <mark
            className="rounded-[3px] px-1 text-inherit"
            style={{ background: HL.unclear.bg, borderBottom: `2px solid ${HL.unclear.line}` }}
          >
            Unclear
          </mark>
        </span>
        <span>Missing items have no quote, so nothing is highlighted for them.</span>
      </p>
    </section>
  );
}
