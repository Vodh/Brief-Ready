// The guided flow: one question or situation at a time, so a beginner can walk through without
// help. Everything happens here, in one path:
// - the question, its "why", the suggestion and each answer's trade-off;
// - "Compare answers": what each answer would change in the project (what-if, nothing saved);
// - "What could this mean?": possible readings of an unclear phrase (AI suggestions);
// - easier follow-ups when an answer is too vague to build from (up to three rounds);
// - scenario cards ("Picture this...") between questions;
// - a finish screen that leads to the brief.

import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

import { api, ApiError } from "../api/client";
import { buildSteps, clarifies, progress } from "../lib/flow";
import type { Step } from "../lib/flow";
import { humanize } from "../lib/labels";
import { quick, rise, slide, softSpring, stagger } from "../lib/motion";
import { GROUP_COPY } from "../lib/questions";
import { useSession } from "../state/SessionContext";
import type { AnswerBody, Question, Scenario, Status, WhatIfOutcome } from "../types";
import { InterpretationCards } from "./InterpretationCards";
import { QuestionField } from "./QuestionField";
import { Button, Card, Chip } from "./ui";
import { WhatIfPanel } from "./WhatIfPanel";

const STATUS_TONE: Record<Status, { chip: "rose" | "amber" | "emerald"; bar: string }> = {
  missing: { chip: "rose", bar: "from-rose-500 to-rose-400" },
  unclear: { chip: "amber", bar: "from-amber-500 to-amber-300" },
  confirmed: { chip: "emerald", bar: "from-emerald-600 to-emerald-400" },
};

function Dots({ round, of = 3 }: { round: number; of?: number }) {
  return (
    <span className="inline-flex items-center gap-1" aria-hidden="true">
      {Array.from({ length: of }, (_, i) => (
        <motion.span
          key={i}
          initial={false}
          animate={{ scale: i < round ? 1 : 0.7, opacity: i < round ? 1 : 0.35 }}
          className="size-2 rounded-full bg-sky-600"
        />
      ))}
    </span>
  );
}

function Toggle({
  open,
  onClick,
  children,
  controls,
}: {
  open: boolean;
  onClick: () => void;
  children: ReactNode;
  controls: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-expanded={open}
      aria-controls={controls}
      className={`inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-sm font-semibold ring-1 transition-colors focus-visible:outline-2 focus-visible:outline-violet-600 ${open ? "bg-violet-700 text-white ring-violet-700" : "bg-white text-slate-800 ring-slate-300 hover:bg-violet-50 hover:ring-violet-300"}`}
    >
      {children}
      <motion.span aria-hidden="true" animate={{ rotate: open ? 180 : 0 }} transition={quick}>
        ▾
      </motion.span>
    </button>
  );
}

function Expand({ id, open, children }: { id: string; open: boolean; children: ReactNode }) {
  return (
    <AnimatePresence initial={false}>
      {open && (
        <motion.div
          id={id}
          initial={{ opacity: 0, height: 0 }}
          animate={{ opacity: 1, height: "auto", transition: softSpring }}
          exit={{ opacity: 0, height: 0, transition: quick }}
          className="overflow-hidden"
        >
          <div className="pt-3">{children}</div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

function QuestionStep({
  q,
  status,
  top,
  onAnswer,
  onSelectItem,
}: {
  q: Question;
  status: Status;
  top: boolean;
  onAnswer: (body: AnswerBody) => Promise<boolean>;
  onSelectItem: (id: string) => void;
}) {
  const { session, busy } = useSession();
  const [compare, setCompare] = useState(false);
  const [meanings, setMeanings] = useState(false);
  if (!session) return null;
  const parent = clarifies(session, q);
  const unclear = session.requirements.find(
    (r) => q.linked_requirements.includes(r.id) && r.status === "unclear" && r.quote,
  );
  const canCompare = q.type === "multiple_choice" || q.type === "yes_no" || !!q.suggested_answer;
  const preview = async (body: AnswerBody): Promise<WhatIfOutcome | null> => {
    try {
      return await api.whatIfAnswer(session.session_id, q.id, body);
    } catch (e) {
      return {
        label: "Your answer",
        value: null,
        custom: true,
        current: false,
        note: null,
        suggested: false,
        error: e instanceof ApiError ? e.message : String(e),
        summary: [],
        settles: [],
        reopens: [],
        hides: [],
        shows: [],
        asks: [],
        easier_follow_up: false,
        flags: [],
        conflicts: [],
        clears_conflicts: [],
        builds: [],
        excludes: [],
        must_implement: [],
        open_before: 0,
        open_after: 0,
      };
    }
  };
  const choose = (o: WhatIfOutcome) => {
    if (o.value === null) return;
    void onAnswer({ value: o.value, custom: o.custom });
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {parent ? (
          <Chip tone="sky">↻ Easier follow-up</Chip>
        ) : (
          <Chip tone={STATUS_TONE[status].chip}>{GROUP_COPY[status].title}</Chip>
        )}
        {top && !parent && <Chip tone="violet">★ Most important</Chip>}
        {q.parent_question_id && !parent && <Chip tone="sky">Because of your last answer</Chip>}
        {q.state === "deferred" && <Chip tone="amber">You skipped this earlier</Chip>}
        {q.decision_area && <Chip>{humanize(q.decision_area)}</Chip>}
        {q.linked_requirements.map((rid) => (
          <button
            key={rid}
            type="button"
            className="rounded font-mono text-xs text-slate-500 underline-offset-2 hover:text-slate-800 hover:underline"
            onClick={() => onSelectItem(rid)}
            aria-label={`Show item ${rid}`}
          >
            {rid}
          </button>
        ))}
      </div>

      {parent && (
        <motion.div
          initial={{ opacity: 0, y: -6 }}
          animate={{ opacity: 1, y: 0 }}
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-sky-50 px-4 py-3 text-sm text-sky-950 ring-1 ring-sky-200"
        >
          <span>
            Let’s pin that down. Following up on <q className="font-semibold">{parent.text}</q>
          </span>
          <span className="flex items-center gap-2 text-xs font-semibold">
            <Dots round={q.follow_up_round} /> Easier question {q.follow_up_round} of 3
          </span>
        </motion.div>
      )}

      <QuestionField
        key={`${q.id}-${q.state}-${q.text}`}
        question={q}
        busy={busy}
        onAnswer={(b) => void onAnswer(b)}
        onPreview={preview}
      />

      <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3">
        {canCompare && (
          <Toggle open={compare} onClick={() => setCompare(!compare)} controls={`${q.id}-compare`}>
            🔮 Compare answers
          </Toggle>
        )}
        {unclear && (
          <Toggle
            open={meanings}
            onClick={() => setMeanings(!meanings)}
            controls={`${q.id}-meanings`}
          >
            🤔 What could “{unclear.quote}” mean?
          </Toggle>
        )}
      </div>
      <Expand id={`${q.id}-compare`} open={compare}>
        <WhatIfPanel target={{ kind: "question", id: q.id }} onChoose={choose} />
      </Expand>
      {unclear && (
        <Expand id={`${q.id}-meanings`} open={meanings}>
          <InterpretationCards
            r={unclear}
            interpretation={session.interpretations.find((i) => i.requirement_id === unclear.id)}
          />
        </Expand>
      )}
    </div>
  );
}

function ScenarioStep({ s, onSkip }: { s: Scenario; onSkip: () => void }) {
  const { run, busy } = useSession();
  const [pick, setPick] = useState("");
  const [compare, setCompare] = useState(false);
  const choose = (responseId: string, label: string) =>
    run(`${s.id}: client chose “${label}”`, (id) => api.chooseResponse(id, s.id, responseId));
  return (
    <article aria-labelledby={`${s.id}-title`} className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Chip tone="violet">🎬 Picture this</Chip>
        <Chip tone={s.origin === "llm" ? "amber" : "slate"}>
          {s.origin === "llm" ? "Proposed by AI" : "Standard situation"}
        </Chip>
        {s.decision_area && <Chip>{humanize(s.decision_area)}</Chip>}
      </div>
      <h3 id={`${s.id}-title`} className="text-xl font-extrabold tracking-tight">
        {s.title}
      </h3>
      <motion.blockquote
        initial={{ opacity: 0, scale: 0.98 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={softSpring}
        className="relative rounded-2xl bg-gradient-to-br from-violet-50 to-fuchsia-50 p-5 text-[15px] leading-relaxed text-slate-800 ring-1 ring-violet-200"
      >
        {s.situation}
      </motion.blockquote>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const r = s.responses.find((x) => x.id === pick);
          if (r) void choose(r.id, r.label);
        }}
        className="space-y-3"
      >
        <fieldset className="space-y-2">
          <legend className="text-sm font-bold">What should happen?</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {s.responses.map((r) => (
              <motion.label
                key={r.id}
                whileTap={{ scale: 0.98 }}
                className="flex cursor-pointer items-start gap-3 rounded-xl border-2 border-slate-200 bg-white px-4 py-3 text-[15px] font-medium transition-colors hover:border-violet-300 has-checked:border-violet-600 has-checked:bg-violet-50 has-focus-visible:outline-2 has-focus-visible:outline-violet-600"
              >
                <input
                  type="radio"
                  name={`${s.id}-response`}
                  value={r.id}
                  checked={pick === r.id}
                  onChange={() => setPick(r.id)}
                  className="mt-1 size-4 shrink-0 accent-violet-700"
                />
                <span>
                  {r.label}{" "}
                  <span className="mt-0.5 block text-xs font-normal text-slate-600">
                    Rule: {r.rule}
                  </span>
                </span>
              </motion.label>
            ))}
          </div>
        </fieldset>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" variant="dark" disabled={busy || !pick}>
            Record the client’s choice
          </Button>
          <Button disabled={busy} onClick={onSkip}>
            Skip for now
          </Button>
        </div>
      </form>
      <div className="border-t border-slate-100 pt-3">
        <Toggle open={compare} onClick={() => setCompare(!compare)} controls={`${s.id}-compare`}>
          🔮 Compare responses
        </Toggle>
        <Expand id={`${s.id}-compare`} open={compare}>
          <WhatIfPanel
            target={{ kind: "scenario", id: s.id }}
            onChoose={(o) => typeof o.value === "string" && void choose(o.value, o.label)}
          />
        </Expand>
      </div>
    </article>
  );
}

function Burst() {
  // A small celebratory burst. Decorative only; reduced motion turns it into a fade.
  const dots = Array.from({ length: 12 }, (_, i) => i);
  return (
    <span
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 grid place-items-center"
    >
      {dots.map((i) => {
        const angle = (i / dots.length) * Math.PI * 2;
        return (
          <motion.span
            key={i}
            className={`absolute size-2 rounded-full ${i % 3 === 0 ? "bg-violet-500" : i % 3 === 1 ? "bg-fuchsia-400" : "bg-emerald-400"}`}
            initial={{ x: 0, y: 0, opacity: 1, scale: 1 }}
            animate={{
              x: Math.cos(angle) * 90,
              y: Math.sin(angle) * 90,
              opacity: 0,
              scale: 0.4,
            }}
            transition={{ duration: 0.9, ease: "easeOut", delay: 0.1 }}
          />
        );
      })}
    </span>
  );
}

function Finished({ onFinish }: { onFinish: () => void }) {
  const { session } = useSession();
  if (!session) return null;
  const open = session.requirements.filter(
    (r) => r.status !== "confirmed" && r.review_state !== "rejected",
  ).length;
  const settled = session.requirements.filter((r) => r.status === "confirmed").length;
  return (
    <motion.div
      variants={stagger(0.08)}
      initial="hidden"
      animate="show"
      className="space-y-4 py-4 text-center"
    >
      <motion.div variants={rise} className="relative mx-auto grid size-20 place-items-center">
        <Burst />
        <motion.span
          initial={{ scale: 0 }}
          animate={{ scale: 1 }}
          transition={{ type: "spring", stiffness: 260, damping: 14 }}
          className="grid size-20 place-items-center rounded-full bg-emerald-600 text-4xl text-white shadow-lg"
        >
          ✓
        </motion.span>
      </motion.div>
      <motion.h3 variants={rise} className="text-2xl font-black tracking-tight">
        That’s everything for now
      </motion.h3>
      <motion.p variants={rise} className="mx-auto max-w-md text-slate-600">
        {settled} item{settled === 1 ? " is" : "s are"} settled.{" "}
        {open > 0
          ? `${open} ${open === 1 ? "is" : "are"} still open and will show as “To be confirmed” in the brief.`
          : "Nothing is left open."}
      </motion.p>
      <motion.div variants={rise}>
        <Button variant="primary" size="lg" onClick={onFinish}>
          Get my brief →
        </Button>
      </motion.div>
    </motion.div>
  );
}

export function GuidedFlow({
  onSelectItem,
  onFinish,
}: {
  onSelectItem: (id: string) => void;
  onFinish: () => void;
}) {
  const { session, queue, run, busy, scenariosLoading } = useSession();
  const [skipped, setSkipped] = useState<Set<string>>(new Set());
  const [jump, setJump] = useState<string | null>(null);
  const [dir, setDir] = useState(1);
  const [trail, setTrail] = useState<string[]>([]);
  const [revisit, setRevisit] = useState<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const firstRender = useRef(true);

  const steps = useMemo(() => (session ? buildSteps(session, skipped) : []), [session, skipped]);
  const current: Step | undefined = steps.find((s) => s.id === jump) ?? steps[0];
  const revisiting = revisit ? session?.questions.find((q) => q.id === revisit) : undefined;
  const shownId = revisiting ? `revisit-${revisiting.id}` : (current?.id ?? "done");
  const p = session ? progress(session) : { done: 0, total: 0 };
  const topIds = new Set(queue.map((q) => q.id));

  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    headingRef.current?.focus({ preventScroll: true });
  }, [shownId]);

  if (!session) return null;

  const answer = async (q: Question, body: AnswerBody) => {
    setDir(1);
    const ok = await run(body.not_decided ? `Marked “not sure yet”` : `Answer saved`, (id) =>
      api.answer(id, q.id, body),
    );
    if (ok) {
      setJump(null);
      setRevisit(null);
      if (!body.not_decided) setTrail((t) => [...t.filter((x) => x !== q.id), q.id]);
    }
    return ok;
  };
  const back = () => {
    const last = trail[trail.length - 1];
    if (!last) return;
    setDir(-1);
    setRevisit(last);
    setTrail((t) => t.slice(0, -1));
  };
  const skip = (id: string) => {
    setDir(1);
    setSkipped((s) => new Set([...s, id]));
    setJump(null);
  };
  const next = steps.filter((s) => s.id !== current?.id).slice(0, 3);
  const pct = p.total ? Math.round((p.done / p.total) * 100) : 100;

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <p className="font-semibold text-slate-800" aria-live="polite">
            {current || revisiting
              ? `Step ${Math.min(p.done + 1, p.total)} of ${p.total}`
              : `All ${p.total} done`}
          </p>
          <div className="flex items-center gap-2">
            <AnimatePresence>
              {scenariosLoading && (
                <motion.span
                  initial={{ opacity: 0, y: 4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0 }}
                  className="inline-flex items-center gap-1.5 rounded-full bg-violet-50 px-2.5 py-1 text-xs font-semibold text-violet-900 ring-1 ring-violet-200"
                  role="status"
                >
                  <span className="size-1.5 animate-ping rounded-full bg-violet-600" />
                  Preparing real-life situations…
                </motion.span>
              )}
            </AnimatePresence>
            {trail.length > 0 && !revisiting && (
              <Button size="sm" variant="ghost" onClick={back}>
                ← Previous
              </Button>
            )}
          </div>
        </div>
        <div
          className="h-2.5 overflow-hidden rounded-full bg-slate-200"
          role="progressbar"
          aria-label="Progress through the questions"
          aria-valuemin={0}
          aria-valuemax={p.total}
          aria-valuenow={p.done}
        >
          <motion.div
            className="h-full rounded-full bg-gradient-to-r from-violet-600 via-fuchsia-500 to-violet-500"
            initial={false}
            animate={{ width: `${pct}%` }}
            transition={softSpring}
          />
        </div>
      </div>

      <Card className="relative overflow-hidden">
        {current && current.kind === "question" && !revisiting && (
          <motion.span
            layoutId="flow-accent"
            aria-hidden="true"
            className={`absolute inset-y-0 left-0 w-1.5 bg-gradient-to-b ${current.q.follow_up_round ? "from-sky-500 to-sky-300" : STATUS_TONE[current.status].bar}`}
          />
        )}
        <div className="p-5 sm:p-7">
          <h3 ref={headingRef} tabIndex={-1} className="sr-only">
            {revisiting
              ? `Change your answer: ${revisiting.text}`
              : current
                ? current.kind === "question"
                  ? `Question: ${current.q.text}`
                  : `Situation: ${current.s.title}`
                : "All done"}
          </h3>
          <AnimatePresence mode="wait" custom={dir} initial={false}>
            <motion.div
              key={shownId}
              custom={dir}
              variants={slide}
              initial="enter"
              animate="center"
              exit="exit"
            >
              {revisiting ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Chip tone="slate">Changing an earlier answer</Chip>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setDir(1);
                        setRevisit(null);
                      }}
                    >
                      Back to where I was →
                    </Button>
                  </div>
                  <p className="text-xs text-slate-600">
                    Changing an answer marks the items that depend on it for a re-check. Nothing is
                    deleted.
                  </p>
                  <QuestionField
                    key={`revisit-${revisiting.id}`}
                    question={revisiting}
                    busy={busy}
                    hideSuggestion
                    onAnswer={(b) => void answer(revisiting, b)}
                  />
                </div>
              ) : !current ? (
                <Finished onFinish={onFinish} />
              ) : current.kind === "question" ? (
                <QuestionStep
                  q={current.q}
                  status={current.status}
                  top={topIds.has(current.q.id)}
                  onAnswer={(b) => answer(current.q, b)}
                  onSelectItem={onSelectItem}
                />
              ) : (
                <ScenarioStep s={current.s} onSkip={() => skip(current.s.id)} />
              )}
            </motion.div>
          </AnimatePresence>
        </div>
      </Card>

      {next.length > 0 && !revisiting && (
        <div className="space-y-2">
          <p className="text-xs font-bold tracking-widest text-slate-500 uppercase">Up next</p>
          <ol className="space-y-1.5">
            <AnimatePresence initial={false}>
              {next.map((s) => (
                <motion.li
                  key={s.id}
                  initial={{ opacity: 0, x: 12 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -12, transition: quick }}
                >
                  <button
                    type="button"
                    onClick={() => {
                      setDir(1);
                      setJump(s.id);
                    }}
                    className="flex w-full items-center gap-3 rounded-xl bg-white/70 px-3 py-2 text-left text-sm text-slate-700 ring-1 ring-slate-200 transition-colors hover:bg-white hover:text-slate-950 focus-visible:outline-2 focus-visible:outline-violet-600"
                  >
                    <span aria-hidden="true" className="text-slate-400">
                      {s.kind === "scenario" ? "🎬" : s.q.follow_up_round ? "↻" : "○"}
                    </span>
                    <span className="line-clamp-1">
                      {s.kind === "scenario" ? `Picture this: ${s.s.title}` : s.q.text}
                    </span>
                  </button>
                </motion.li>
              ))}
            </AnimatePresence>
          </ol>
        </div>
      )}
    </div>
  );
}
