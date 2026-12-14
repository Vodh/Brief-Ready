// What-if explorer (E12): every possible answer side by side, with what it would change in the
// project: items it settles, questions it makes unnecessary, new or easier questions, flags,
// conflicts, and what enters the build checklist. Previews are computed on a copy on the server:
// nothing is recorded until the person presses "Choose this".

import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";

import { api, ApiError } from "../api/client";
import { rise, stagger } from "../lib/motion";
import { useSession } from "../state/SessionContext";
import type { WhatIf, WhatIfOutcome } from "../types";
import { Button, Chip } from "./ui";

type Target = { kind: "question"; id: string } | { kind: "scenario"; id: string };

const LINE_ICON: [RegExp, string][] = [
  [/^Not specific enough/, "↻"],
  [/^Opens .*conflict/, "⚡"],
  [/^Flags /, "⚠"],
  [/^Settles /, "✓"],
  [/^Re-opens /, "↺"],
  [/^Adds to the build/, "＋"],
  [/^Leaves out/, "−"],
  [/no longer needed/, "⤫"],
  [/^Brings back/, "↩"],
  [/^Raises /, "?"],
  [/^Open questions/, "#"],
];

function icon(line: string): string {
  return LINE_ICON.find(([re]) => re.test(line))?.[1] ?? "•";
}

function tone(o: WhatIfOutcome): string {
  if (o.error) return "ring-slate-200 bg-slate-50";
  if (o.conflicts.length || o.flags.length) return "ring-amber-300 bg-amber-50/60";
  if (o.easier_follow_up) return "ring-sky-200 bg-sky-50/60";
  return "ring-slate-200 bg-white";
}

export function OutcomeCard({
  o,
  onChoose,
  busy,
}: {
  o: WhatIfOutcome;
  onChoose?: () => void;
  busy: boolean;
}) {
  const fewer = o.open_before - o.open_after;
  return (
    <motion.li
      variants={rise}
      layout
      className={`flex flex-col gap-2 rounded-2xl p-4 text-sm ring-1 ${tone(o)}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="text-base font-extrabold text-slate-900">{o.label}</h4>
        {o.suggested && <Chip tone="violet">💡 Suggested</Chip>}
        {o.current && <Chip tone="emerald">✓ Current answer</Chip>}
      </div>
      {o.note && (
        <p className="text-slate-700">
          <span className="font-semibold">Trade-off: </span>
          {o.note}
        </p>
      )}
      {o.error ? (
        <p className="text-slate-600">{o.error}</p>
      ) : (
        <ul className="space-y-1.5" aria-label={`What “${o.label}” would change`}>
          {o.summary.map((line) => (
            <li key={line} className="flex gap-2 text-slate-800">
              <span
                aria-hidden="true"
                className="grid size-5 shrink-0 place-items-center rounded-full bg-slate-900/5 text-xs font-bold"
              >
                {icon(line)}
              </span>
              <span>{line}</span>
            </li>
          ))}
        </ul>
      )}
      {!o.error && !o.current && fewer > 0 && (
        <div className="mt-auto pt-1" aria-hidden="true">
          <div className="h-1.5 overflow-hidden rounded-full bg-slate-200">
            <motion.div
              className="h-full rounded-full bg-emerald-500"
              initial={{ width: 0 }}
              animate={{ width: `${Math.min(100, (fewer / Math.max(1, o.open_before)) * 100)}%` }}
              transition={{ type: "spring", stiffness: 120, damping: 20, delay: 0.15 }}
            />
          </div>
          <p className="mt-1 text-xs text-emerald-800">
            {fewer} fewer question{fewer === 1 ? "" : "s"} to answer
          </p>
        </div>
      )}
      {onChoose && !o.current && !o.error && (
        <Button
          size="sm"
          variant="primary"
          className="mt-1 self-start"
          disabled={busy}
          onClick={onChoose}
        >
          Choose <span className="sr-only">“{o.label}”</span>
        </Button>
      )}
    </motion.li>
  );
}

/** Loads and shows the previews for one question or scenario. */
export function WhatIfPanel({
  target,
  onChoose,
}: {
  target: Target;
  onChoose?: (o: WhatIfOutcome) => void;
}) {
  const { session, busy, version } = useSession();
  const [data, setData] = useState<WhatIf | null>(null);
  const [error, setError] = useState<string | null>(null);
  const sid = session?.session_id;

  useEffect(() => {
    if (!sid) return;
    let live = true;
    const load =
      target.kind === "question" ? api.whatIf(sid, target.id) : api.scenarioWhatIf(sid, target.id);
    load
      .then((d) => {
        if (!live) return;
        setData(d);
        setError(null);
      })
      .catch((e: unknown) => live && setError(e instanceof ApiError ? e.message : String(e)));
    return () => {
      live = false;
    };
    // `version` changes after every recorded change: previews follow the live session.
  }, [sid, target.kind, target.id, version]);

  if (error) {
    return (
      <p className="rounded-xl bg-rose-50 p-3 text-sm text-rose-900 ring-1 ring-rose-200">
        Could not load the preview: {error}
      </p>
    );
  }
  if (!data) {
    return (
      <div className="grid gap-3 sm:grid-cols-2" aria-busy="true" aria-label="Loading preview">
        {[0, 1].map((i) => (
          <div key={i} className="h-36 animate-pulse rounded-2xl bg-slate-200/70" />
        ))}
      </div>
    );
  }
  if (data.outcomes.length === 0) {
    return (
      <p className="text-sm text-slate-600">
        There are no ready-made answers to compare here. Type an answer and press{" "}
        <strong>What would this change?</strong> to preview it.
      </p>
    );
  }
  return (
    <div className="space-y-2">
      <p className="text-xs text-slate-600">
        A preview: nothing is saved until you choose. Trade-offs are suggestions, not facts about
        the client.
      </p>
      <AnimatePresence mode="popLayout">
        <motion.ul
          key={data.target_id}
          variants={stagger(0.07)}
          initial="hidden"
          animate="show"
          className={`grid gap-3 ${data.outcomes.length > 2 ? "md:grid-cols-2 xl:grid-cols-3" : "sm:grid-cols-2"}`}
        >
          {data.outcomes.map((o) => (
            <OutcomeCard
              key={o.label}
              o={o}
              busy={busy}
              onChoose={onChoose ? () => onChoose(o) : undefined}
            />
          ))}
        </motion.ul>
      </AnimatePresence>
    </div>
  );
}
