// Screen 3 (approved design, "Review workspace"): a navy summary band, then the original request
// with the selected item's evidence, the questions for the client (guided, one at a time, or all
// at once), and the requirements list. Scenarios, build rules and history sit below. "Build
// brief" opens screen 4.

import { animate, AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { DecisionHistory } from "../components/DecisionHistory";
import { GuidedFlow } from "../components/GuidedFlow";
import { HelpSection } from "../components/HelpSection";
import { ImpactFlags } from "../components/ImpactFlags";
import { OriginalRequestPanel } from "../components/OriginalRequestPanel";
import { QuestionQueue } from "../components/QuestionQueue";
import { RequirementTable } from "../components/RequirementTable";
import { ScenarioList } from "../components/ScenarioCard";
import { SemanticLockPanel } from "../components/SemanticLockPanel";
import { Tabs } from "../components/Tabs";
import { RED_BUTTON, Slash, TopBar } from "../components/TopBar";
import { ArrowIcon, PageBackdrop } from "../design/Landscape";
import { PAGE_BACKGROUND, requestTitle } from "../design/page";
import { progress } from "../lib/flow";
import { quick, softSpring } from "../lib/motion";
import { useSession } from "../state/SessionContext";
import type { ProjectSession, Status } from "../types";

const STAT: Record<Status, { label: string; hint: string; color: string }> = {
  confirmed: { label: "Confirmed", hint: "quoted & specific", color: "#4ADE80" },
  unclear: { label: "Unclear", hint: "vague or hedged", color: "#FACC15" },
  missing: { label: "Missing", hint: "not mentioned", color: "#FCA5A5" },
};

/** A number that counts up when it first appears or changes. Plain text for reduced motion. */
function CountUp({ value }: { value: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const reduce = useReducedMotion();
  const from = useRef(0);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (reduce) {
      node.textContent = String(value);
      return;
    }
    const controls = animate(from.current, value, {
      duration: 0.8,
      ease: "easeOut",
      onUpdate: (v) => {
        node.textContent = String(Math.round(v));
      },
    });
    from.current = value;
    return () => controls.stop();
  }, [value, reduce]);
  return <span ref={ref}>{value}</span>;
}

function SummaryBand({ session }: { session: ProjectSession }) {
  const count = (s: Status) => session.requirements.filter((r) => r.status === s).length;
  const p = progress(session);
  const conflicts = session.conflicts.filter((c) => !c.resolved).length;
  const recheck = session.requirements.filter((r) => r.flags.includes("impact_review")).length;
  const box = "flex items-center gap-3 rounded-2xl border px-3 py-2.5 sm:px-[18px] sm:py-3.5";
  return (
    <section
      aria-label="Summary"
      className="relative z-[2] bg-brand-navy px-4 py-3.5 text-white sm:px-7 sm:py-[22px] lg:px-10"
    >
      <ul className="m-0 mx-auto grid max-w-[1760px] list-none grid-cols-3 items-stretch gap-2 p-0 sm:flex sm:flex-wrap sm:gap-3.5">
        {(["confirmed", "unclear", "missing"] as const).map((s) => (
          <li
            key={s}
            className={`${box} flex-[1_1_160px] flex-col items-start gap-0.5! border-white/10 bg-white/[0.06] sm:flex-row sm:items-center sm:gap-3!`}
          >
            <span className="text-2xl leading-none font-extrabold tracking-[-0.03em] tabular-nums sm:text-[32px]">
              <CountUp value={count(s)} />
            </span>
            <span className="flex flex-col">
              <span className="text-[13px] font-bold" style={{ color: STAT[s].color }}>
                ● {STAT[s].label}
              </span>
              <span className="hidden text-xs text-brand-powder sm:block">{STAT[s].hint}</span>
            </span>
          </li>
        ))}
        <li className={`${box} col-span-3 flex-[2_1_300px] border-white/10 bg-white/[0.06]`}>
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <p className="m-0 text-sm text-white">
              <b>
                {p.done} of {p.total} answered
              </b>
              {p.done < p.total && (
                <span className="hidden text-brand-powder sm:inline">
                  {" "}
                  · open ones stay “To be confirmed”
                </span>
              )}
            </p>
            <div
              className="h-2 overflow-hidden rounded-full bg-white/15"
              role="progressbar"
              aria-label="Questions answered"
              aria-valuemin={0}
              aria-valuemax={p.total}
              aria-valuenow={p.done}
            >
              <motion.div
                className="h-full rounded-full bg-brand-red"
                initial={false}
                animate={{ width: `${p.total ? (p.done / p.total) * 100 : 100}%` }}
                transition={softSpring}
              />
            </div>
          </div>
        </li>
        {(conflicts > 0 || recheck > 0) && (
          <li
            className={`${box} col-span-3 flex-[2_1_300px] border-[rgba(248,113,113,0.35)] bg-[rgba(248,113,113,0.12)]`}
          >
            <svg
              width="22"
              height="22"
              viewBox="0 0 24 24"
              fill="none"
              stroke="#FCA5A5"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
              className="flex-none"
            >
              <path d="M12 3l9.5 17h-19z" />
              <path d="M12 10v4M12 17h.01" />
            </svg>
            <a
              href="#impact-title"
              className="text-sm leading-snug text-[#FDE2E2] hover:text-white"
            >
              <b className="text-white">Needs attention:</b>{" "}
              {[
                conflicts && `${conflicts} conflict${conflicts === 1 ? "" : "s"} to settle`,
                recheck && `${recheck} item${recheck === 1 ? "" : "s"} to re-check`,
              ]
                .filter(Boolean)
                .join(" · ")}
            </a>
          </li>
        )}
      </ul>
    </section>
  );
}

const PANEL = "rounded-[20px] border border-brand-line bg-white p-[22px]";

export function WorkspacePage({ onBrief, onHome }: { onBrief: () => void; onHome: () => void }) {
  const { session } = useSession();
  const [tab, setTab] = useState("scenarios");
  const [view, setView] = useState<"guided" | "list">("guided");
  const [selected, setSelected] = useState<string | null>(null);
  if (!session) return null;

  const reqs = session.requirements;
  const selectItem = (id: string) => {
    setSelected(id);
    document.getElementById("requirements-title")?.scrollIntoView({ block: "nearest" });
  };

  return (
    <div
      className="relative flex min-h-dvh flex-col overflow-hidden"
      style={{ background: PAGE_BACKGROUND }}
    >
      <PageBackdrop />
      <TopBar
        wide
        solid
        onLogo={onHome}
        logoLabel="(start over)"
        crumbs={
          <>
            <Slash />
            <span className="max-w-[22rem] truncate text-[15px] font-semibold text-slate-900">
              Request review · {requestTitle(session.original_text)}
            </span>
          </>
        }
        actions={
          <>
            <button
              type="button"
              onClick={onHome}
              aria-label="Start over"
              className="br-btn min-h-11 min-w-11 rounded-full px-3 py-2 text-sm font-semibold whitespace-nowrap text-slate-900 ring-1 ring-slate-300 ring-inset hover:bg-white sm:px-4"
            >
              <span aria-hidden="true">↺</span>
              <span className="hidden sm:inline"> Start over</span>
            </button>
            <button type="button" onClick={onBrief} className={RED_BUTTON}>
              Build brief
              <ArrowIcon size={15} />
            </button>
          </>
        }
      />
      <SummaryBand session={session} />

      <main
        id="main"
        className="relative z-[2] mx-auto box-border flex w-full max-w-[1760px] flex-1 flex-col gap-5 px-5 pt-10 pb-[260px] sm:px-7 lg:px-10"
      >
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">Here’s what we found</h1>
          <p className="m-0 text-slate-600">
            {reqs.length} items in your request. Answer the client questions to fill the gaps; open
            points stay “To be confirmed”.
          </p>
        </div>
        {session.used_saved_responses && (
          <p
            role="note"
            className="m-0 rounded-2xl bg-sky-50 px-4 py-3 text-sm text-sky-950 ring-1 ring-sky-200"
          >
            <strong>Demo mode:</strong> this analysis used responses recorded earlier for this exact
            request, not a live AI call.
          </p>
        )}
        {session.notices.map((n) => (
          <p
            key={n}
            role="note"
            className="m-0 rounded-2xl bg-white px-4 py-3 text-sm text-slate-800 ring-1 ring-slate-200"
          >
            {n}
          </p>
        ))}
        <ImpactFlags
          requirements={reqs}
          conflicts={session.conflicts}
          onSelect={selectItem}
          onSelectQuestion={() => document.getElementById("questions-title")?.scrollIntoView()}
        />

        <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.9fr)] xl:grid-cols-[minmax(260px,1fr)_minmax(0,2.2fr)_minmax(360px,1.35fr)]">
          {/* Ask the client: first on small screens, the wide middle column on large ones. */}
          <section
            aria-labelledby="questions-title"
            className={`${PANEL} order-1 flex min-w-0 flex-col gap-4 lg:order-2 lg:col-span-1`}
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-col">
                <h2 id="questions-title" className="m-0 text-xl tracking-[-0.02em]">
                  Ask the client
                </h2>
                <span className="text-xs text-slate-600">
                  ranked by impact · most important first
                </span>
              </div>
              <div
                role="group"
                aria-label="How to show the questions"
                className="inline-flex gap-1 rounded-full bg-slate-100 p-1 text-[13px] font-semibold"
              >
                {(
                  [
                    ["guided", "One at a time"],
                    ["list", "All questions"],
                  ] as const
                ).map(([v, label]) => (
                  <button
                    key={v}
                    type="button"
                    aria-pressed={view === v}
                    onClick={() => setView(v)}
                    className={`br-btn min-h-9 rounded-full px-3.5 py-2 ${view === v ? "bg-white text-slate-900 shadow-[0_2px_8px_rgba(29,53,87,0.12)]" : "text-brand-link hover:text-slate-900"}`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={view}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8, transition: quick }}
              >
                {view === "guided" ? (
                  <GuidedFlow onSelectItem={selectItem} onFinish={onBrief} />
                ) : (
                  <>
                    <p className="mb-4 text-sm text-slate-600">
                      Pick an answer, or press <strong>Use this</strong> to take the suggestion. Not
                      sure? Press <strong>Not sure yet</strong> and move on.
                    </p>
                    <QuestionQueue onSelectItem={selectItem} />
                  </>
                )}
              </motion.div>
            </AnimatePresence>
          </section>

          {/* Original request and the selected item's evidence. */}
          <aside
            aria-label="Original request"
            className="order-2 flex min-w-0 flex-col gap-4 lg:order-1 lg:row-span-2 xl:row-span-1"
          >
            <OriginalRequestPanel
              original={session.original_text}
              requirements={reqs}
              selectedId={selected}
              onSelect={setSelected}
            />
            <EvidenceCard id={selected} />
          </aside>

          {/* Requirements with their labels. */}
          <section
            aria-labelledby="requirements-title"
            className={`${PANEL} order-3 flex min-w-0 scroll-mt-24 flex-col gap-3.5 lg:col-start-2 xl:sticky xl:top-24 xl:col-start-auto xl:max-h-[calc(100vh-7rem)] xl:overflow-y-auto`}
          >
            <div className="flex flex-col">
              <h2 id="requirements-title" className="m-0 text-xl tracking-[-0.02em]">
                Requirements
              </h2>
              <span className="text-xs text-slate-600">
                select one to see its evidence and actions
              </span>
            </div>
            <RequirementTable
              requirements={reqs}
              interpretations={session.interpretations}
              selectedId={selected}
              onSelect={setSelected}
            />
          </section>
        </div>

        <section aria-labelledby="more-title" className={`${PANEL} flex flex-col gap-4`}>
          <div className="flex flex-col">
            <h2 id="more-title" className="m-0 text-xl tracking-[-0.02em]">
              Scenarios, build rules & history
            </h2>
            <span className="text-xs text-slate-600">
              Optional: “what happens when…” situations, the Semantic Lock, and every decision (each
              one can be undone).
            </span>
          </div>
          <Tabs
            label="Details"
            active={tab}
            onChange={setTab}
            tabs={[
              {
                id: "scenarios",
                label: "Scenarios",
                badge: session.scenarios.length ? String(session.scenarios.length) : undefined,
                content: <ScenarioList onSelectItem={selectItem} />,
              },
              {
                id: "lock",
                label: "Build rules",
                content: <SemanticLockPanel lock={session.lock} />,
              },
              {
                id: "history",
                label: "History",
                badge: String(session.decisions.length),
                content: <DecisionHistory />,
              },
            ]}
          />
        </section>

        <HelpSection />
      </main>
    </div>
  );
}

/** The selected item's evidence: the exact quote and its character span, or why there is none. */
function EvidenceCard({ id }: { id: string | null }) {
  const { session } = useSession();
  const r = session?.requirements.find((x) => x.id === id);
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={r?.id ?? "none"}
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, transition: quick }}
        className="flex flex-col gap-2.5 rounded-[20px] border border-brand-line bg-white p-5"
        aria-live="polite"
      >
        {!r ? (
          <p className="m-0 text-sm text-slate-600">
            Select a highlight or a requirement to see its evidence here.
          </p>
        ) : (
          <>
            <span className="font-mono text-xs font-medium text-brand-link">{r.id} · Evidence</span>
            <span className="text-[17px] font-bold">{r.text}</span>
            {r.quote && r.span ? (
              <>
                <code className="rounded-[10px] bg-slate-50 px-3 py-2.5 font-mono text-[13px] leading-normal text-slate-900">
                  “{r.quote}”
                </code>
                <span className="inline-flex items-center gap-1.5 text-[13px] text-emerald-900">
                  <svg
                    width="14"
                    height="14"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d="M5 12l5 5 9-10" />
                  </svg>
                  Exact match · characters {r.span[0]}–{r.span[1]}
                </span>
              </>
            ) : r.source_type === "client_answer" ? (
              <span className="text-sm leading-normal text-brand-link">
                Confirmed by the client’s answer to {r.linked_questions.join(", ")}.
              </span>
            ) : (
              <span className="text-sm leading-normal text-brand-link">
                No quote. Nothing in the request covers this, so it stays <b>To be confirmed</b>.
              </span>
            )}
            {r.open_detail && (
              <span className="text-[13px] text-brand-link">Open detail: {r.open_detail}</span>
            )}
          </>
        )}
      </motion.div>
    </AnimatePresence>
  );
}
