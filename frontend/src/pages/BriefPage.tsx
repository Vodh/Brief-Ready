// Screen 4 (approved design, "Brief + Semantic Lock"): the draft brief built only from the
// validated registry (the server's brief data), the deliverable checklist, the phased plan and the
// Semantic Lock, then the editable Markdown with Copy / Download / PDF. Unknowns stay
// "To be confirmed"; AI suggestions are labelled as such (rules 4 and 5).

import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

import { api, ApiError } from "../api/client";
import { BriefEditor } from "../components/BriefEditor";
import { HelpSection } from "../components/HelpSection";
import { Slash, TopBar } from "../components/TopBar";
import { Button } from "../components/ui";
import { PageBackdrop, StatusIcon } from "../design/Landscape";
import { PAGE_BACKGROUND, requestTitle } from "../design/page";
import { typoHints } from "../lib/brief";
import { approveBlocker } from "../lib/review";
import { useSession } from "../state/SessionContext";
import type { Brief, LockEntry } from "../types";

interface BriefData {
  confirmed?: { id: string; text: string; evidence: string; review: string }[];
  checklist?: string[];
  not_included?: string[];
  to_confirm?: { label: string; where: string }[];
  acceptance_criteria?: string[];
  fields?: Record<string, string>;
  conflicts?: { id: string; description: string }[];
  remaining_questions?: {
    id: string;
    text: string;
    explanation: string | null;
    suggested_answer: string | null;
  }[];
  unasked?: { id: string; status: string; question: string }[];
  rules?: { id: string; title: string; rule: string }[];
  readings?: { id: string; label: string; description: string }[];
  answered_count?: number;
  tbc?: string;
}

const TBC = "To be confirmed";

function TbcBadge() {
  return (
    <span className="self-start rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
      {TBC}
    </span>
  );
}

function Section({
  title,
  aside,
  children,
}: {
  title: string;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="m-0 text-xl tracking-[-0.02em]">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

function LockCard({
  tone,
  title,
  items,
  empty,
  note,
  icon,
}: {
  tone: "green" | "red" | "amber";
  title: string;
  items: LockEntry[];
  empty: string;
  note?: string;
  icon: ReactNode;
}) {
  const style = {
    green: { border: "border-emerald-200", badge: "bg-emerald-100 text-emerald-900" },
    red: { border: "border-rose-200", badge: "bg-rose-100 text-rose-900" },
    amber: { border: "border-amber-200", badge: "bg-amber-100 text-amber-900" },
  }[tone];
  return (
    <div
      className={`br-lift flex flex-col gap-2.5 rounded-[20px] border bg-white p-5 ${style.border}`}
    >
      <h3
        className={`m-0 inline-flex items-center gap-1.5 self-start rounded-full px-3 py-[5px] font-sans text-[13px] font-bold ${style.badge}`}
      >
        {icon}
        {title} ({items.length})
      </h3>
      <ul className="m-0 pl-[18px] text-sm leading-[1.8] text-slate-900">
        {items.length === 0 && <li>{empty}</li>}
        {items.map((e) => (
          <li key={e.item_id}>
            {e.text} <span className="font-mono text-[11px] text-slate-600">{e.item_id}</span>
          </li>
        ))}
      </ul>
      {note && <p className="m-0 text-xs text-slate-600">{note}</p>}
    </div>
  );
}

export function BriefPage({ onBack, onHome }: { onBack: () => void; onHome: () => void }) {
  const { session, version, approveMany, busy } = useSession();
  const [brief, setBrief] = useState<Brief | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [done, setDone] = useState<Record<number, boolean>>({});
  const heading = useRef<HTMLHeadingElement>(null);
  const copyTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const id = session?.session_id;

  useEffect(() => {
    heading.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onBack();
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      clearTimeout(copyTimer.current);
    };
  }, [onBack]);

  useEffect(() => {
    if (!id) return;
    let live = true;
    api
      .brief(id)
      .then((b) => {
        if (!live) return;
        setBrief(b);
        setText(b.markdown);
        setError(null);
      })
      .catch((e: unknown) => live && setError(e instanceof ApiError ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, [id, version]);

  if (!session) return null;
  const d = (brief?.data ?? {}) as BriefData;
  const lock = session.lock;
  const approvable = session.requirements.filter(
    (r) => r.status === "confirmed" && r.review_state === "pending" && approveBlocker(r) === null,
  );
  const openQuestions = (d.remaining_questions?.length ?? 0) + (d.unasked?.length ?? 0);
  const conflicts = d.conflicts ?? [];
  const typos = typoHints(brief?.data);
  const checklist = d.checklist ?? [];
  const ticked = checklist.filter((_, i) => done[i]).length;
  const fields = Object.entries(d.fields ?? {});
  const timeline = d.fields?.["Timeline"] ?? TBC;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      clearTimeout(copyTimer.current);
      copyTimer.current = setTimeout(() => setCopied(false), 1800);
    } catch {
      setError("Copy failed. Select the text in “Edit Markdown” and copy it.");
    }
  };

  const phases = [
    {
      n: "Phase 1",
      t: "Clarify",
      d:
        openQuestions || conflicts.length
          ? `Settle ${[
              openQuestions && `${openQuestions} open question${openQuestions === 1 ? "" : "s"}`,
              conflicts.length &&
                `${conflicts.length} conflict${conflicts.length === 1 ? "" : "s"}`,
            ]
              .filter(Boolean)
              .join(" and ")} with the client.`
          : "Nothing left to settle.",
    },
    { n: "Phase 2", t: "Build", d: "Implement the approved items in the checklist." },
    { n: "Phase 3", t: "Review & accept", d: "Check the work against the acceptance criteria." },
    { n: "Phase 4", t: "Launch", d: `Timeline: ${timeline}.` },
  ];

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
            <button
              type="button"
              onClick={onBack}
              className="text-[15px] font-medium text-brand-link hover:text-slate-900"
            >
              Review
            </button>
            <Slash />
            <span className="text-[15px] font-semibold text-slate-900">Brief</span>
          </>
        }
        actions={
          <>
            <button
              type="button"
              onClick={onBack}
              aria-label="Back to review"
              className="br-btn inline-flex min-h-11 items-center rounded-full border-[1.5px] border-slate-300 bg-white px-3.5 py-2.5 text-sm font-semibold whitespace-nowrap text-slate-900 sm:px-[18px]"
            >
              <span aria-hidden="true" className="sm:hidden">
                ← Back
              </span>
              <span aria-hidden="true" className="hidden sm:inline">
                Back to review
              </span>
            </button>
            <button
              type="button"
              onClick={() => void copy()}
              disabled={!text}
              className={`br-btn inline-flex min-h-11 items-center gap-2 rounded-full px-4 py-2.5 text-sm font-semibold whitespace-nowrap text-white sm:px-5 ${copied ? "bg-emerald-700" : "bg-brand-navy"}`}
            >
              {copied ? "✓ Copied" : "Copy brief"}
            </button>
          </>
        }
      />

      <main
        id="main"
        className="relative z-[2] mx-auto box-border flex w-full max-w-[1760px] flex-1 flex-col gap-6 px-5 pt-12 pb-[260px] sm:px-7 lg:px-10"
      >
        <p role="status" aria-live="polite" className="sr-only">
          {copied ? "Brief copied to the clipboard." : ""}
        </p>
        {error && (
          <p
            role="alert"
            className="m-0 rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-900 ring-1 ring-rose-200"
          >
            {error}
          </p>
        )}
        {(approvable.length > 0 ||
          openQuestions > 0 ||
          conflicts.length > 0 ||
          typos.length > 0) && (
          <section
            aria-label="Before you send it"
            className="flex flex-col gap-2 rounded-2xl bg-amber-50 p-4 text-sm text-amber-950 ring-1 ring-amber-200"
          >
            {approvable.length > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="m-0">
                  <strong>{approvable.length} items</strong> are confirmed by the request but not
                  signed off by you yet, so they are not in “Must implement”.
                </p>
                <Button
                  size="sm"
                  variant="success"
                  disabled={busy}
                  onClick={() => approveMany(approvable.map((r) => r.id))}
                >
                  ✓ Approve all {approvable.length}
                </Button>
              </div>
            )}
            {conflicts.length > 0 && (
              <p className="m-0">
                <strong>
                  {conflicts.length} {conflicts.length === 1 ? "conflict needs" : "conflicts need"}
                </strong>{" "}
                a decision: an answer and the request disagree. Both are kept under “Conflicts to
                resolve”. Settle {conflicts.length === 1 ? "it" : "them"} under{" "}
                <strong>Needs attention</strong> in the review.
              </p>
            )}
            {openQuestions > 0 && (
              <p className="m-0">
                <strong>{openQuestions} questions</strong> are still open. They are listed as “To be
                confirmed”, with any suggested answer shown as a suggestion, not a decision.
              </p>
            )}
            {typos.length > 0 && (
              <div>
                <p className="m-0">
                  <strong>Possible spelling mistakes</strong> in typed answers. The brief shows
                  answers exactly as typed, so fix them with <strong>Change</strong> in the review:
                </p>
                <ul className="mt-1 list-disc pl-5">
                  {typos.map((t) => (
                    <li key={`${t.question_id}-${t.word}`}>
                      “{t.word}” in {t.question_id}: did you mean “{t.suggestion}”?
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}

        <div className="flex flex-wrap items-start gap-6">
          <article className="box-border flex min-w-0 flex-[999_1_560px] flex-col gap-7 rounded-3xl border border-brand-line bg-white p-6 shadow-[0_24px_60px_-36px_rgba(29,53,87,0.35)] sm:p-10">
            <div className="flex flex-col gap-2.5 border-b border-[#E3EFEF] pb-6">
              <span className="font-mono text-xs text-brand-link">
                DRAFT BRIEF · {d.answered_count ?? 0} client answer
                {d.answered_count === 1 ? "" : "s"}
              </span>
              <h1
                ref={heading}
                tabIndex={-1}
                className="m-0 text-[clamp(28px,4vw,40px)] font-extrabold tracking-[-0.035em] focus:outline-none"
              >
                Your project brief
              </h1>
              <p className="m-0 text-sm text-slate-600">“{requestTitle(session.original_text)}”</p>
              <p className="m-0 text-base leading-relaxed text-brand-link">
                Only confirmed or approved items appear as requirements. Everything else is marked{" "}
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[13px] font-semibold text-amber-900">
                  {TBC}
                </span>
                .
              </p>
            </div>

            {!brief && !error && (
              <p className="m-0 text-sm text-slate-600">Preparing your brief…</p>
            )}

            {brief && (
              <>
                <Section title="Confirmed requirements">
                  {(d.confirmed ?? []).length === 0 ? (
                    <TbcBadge />
                  ) : (
                    <ul className="m-0 grid list-none grid-cols-[repeat(auto-fit,minmax(240px,1fr))] gap-2.5 p-0">
                      {(d.confirmed ?? []).map((c) => (
                        <li
                          key={c.id}
                          className="flex items-start gap-2.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-3"
                        >
                          <span className="mt-0.5 text-emerald-700">
                            <StatusIcon status="confirmed" size={18} />
                          </span>
                          <span className="flex flex-col gap-0.5">
                            <span className="text-sm font-semibold">{c.text}</span>
                            <span className="font-mono text-[11px] text-emerald-900">
                              {c.id} · {c.review === "approved" ? "approved" : "not signed off yet"}
                            </span>
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </Section>

                <Section
                  title="Deliverable checklist"
                  aside={
                    checklist.length > 0 && (
                      <span className="text-[13px] text-slate-600">
                        {ticked} of {checklist.length} done
                      </span>
                    )
                  }
                >
                  {checklist.length === 0 ? (
                    <p className="m-0 flex flex-col gap-1 text-sm text-slate-600">
                      <TbcBadge />
                      No deliverable is confirmed and approved yet.
                    </p>
                  ) : (
                    <div className="flex flex-col gap-1">
                      {checklist.map((item, i) => (
                        <label
                          key={item}
                          className="flex min-h-11 cursor-pointer items-center gap-3 rounded-[10px] px-3 py-2.5 text-[15px] transition-colors hover:bg-[#E3F2F3]"
                        >
                          <input
                            type="checkbox"
                            checked={!!done[i]}
                            onChange={() => setDone({ ...done, [i]: !done[i] })}
                            className="size-[18px] flex-none accent-brand-link"
                          />
                          <span className={done[i] ? "text-slate-500 line-through" : ""}>
                            {item}
                          </span>
                        </label>
                      ))}
                    </div>
                  )}
                  {(d.to_confirm ?? []).length > 0 && (
                    <p className="m-0 text-sm text-slate-600">
                      Usually part of this kind of project, not confirmed yet:{" "}
                      {(d.to_confirm ?? []).map((p) => `${p.label} (${p.where})`).join(", ")}.
                    </p>
                  )}
                  {(d.not_included ?? []).length > 0 && (
                    <p className="m-0 text-sm text-slate-600">
                      Not included (the client said no): {(d.not_included ?? []).join(", ")}.
                    </p>
                  )}
                </Section>

                <section className="grid grid-cols-[repeat(auto-fit,minmax(240px,1fr))] gap-4">
                  <div className="flex flex-col gap-2 rounded-2xl border border-[#E3EFEF] p-[18px]">
                    <h3 className="m-0 text-[15px]">Acceptance criteria</h3>
                    {(d.acceptance_criteria ?? []).length === 0 ? (
                      <>
                        <TbcBadge />
                        <p className="m-0 text-[13px] leading-normal text-slate-600">
                          Waiting on the client: how the project counts as done.
                        </p>
                      </>
                    ) : (
                      <ul className="m-0 pl-4 text-sm">
                        {(d.acceptance_criteria ?? []).map((a) => (
                          <li key={a}>{a}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <div className="flex flex-col gap-2 rounded-2xl border border-[#E3EFEF] p-[18px]">
                    <h3 className="m-0 text-[15px]">Timeline</h3>
                    {timeline === TBC ? (
                      <TbcBadge />
                    ) : (
                      <span className="text-sm font-semibold">{timeline}</span>
                    )}
                  </div>
                </section>

                {fields.length > 0 && (
                  <Section title="Summary">
                    <dl className="m-0 grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-[minmax(10rem,auto)_1fr]">
                      {fields.map(([k, v]) => (
                        <div key={k} className="contents">
                          <dt className="text-sm font-semibold text-slate-900">{k}</dt>
                          <dd className="m-0 text-sm">{v === TBC ? <TbcBadge /> : v}</dd>
                        </div>
                      ))}
                    </dl>
                  </Section>
                )}

                {((d.rules ?? []).length > 0 || (d.readings ?? []).length > 0) && (
                  <Section title="Decided with the client">
                    <ul className="m-0 flex list-disc flex-col gap-1.5 pl-5 text-sm">
                      {(d.rules ?? []).map((r) => (
                        <li key={r.id}>
                          <strong>{r.title}:</strong> {r.rule}
                        </li>
                      ))}
                      {(d.readings ?? []).map((r) => (
                        <li key={r.id}>
                          <strong>{r.id} means:</strong> {r.label}. {r.description}
                        </li>
                      ))}
                    </ul>
                  </Section>
                )}

                {conflicts.length > 0 && (
                  <Section title="Conflicts to resolve">
                    <ul className="m-0 flex list-disc flex-col gap-1.5 pl-5 text-sm">
                      {conflicts.map((c) => (
                        <li key={c.id}>
                          <strong>{c.id}:</strong> {c.description}
                        </li>
                      ))}
                    </ul>
                  </Section>
                )}

                {openQuestions > 0 && (
                  <Section title="Remaining questions for the client">
                    <ol className="m-0 flex flex-col gap-2 pl-5 text-sm">
                      {(d.remaining_questions ?? []).map((q) => (
                        <li key={q.id}>
                          {q.text}{" "}
                          {q.suggested_answer && (
                            <span className="text-slate-600">
                              (suggested: {q.suggested_answer}; AI suggestion, not agreed)
                            </span>
                          )}
                        </li>
                      ))}
                      {(d.unasked ?? []).map((u) => (
                        <li key={u.id}>{u.question}</li>
                      ))}
                    </ol>
                  </Section>
                )}

                <Section title="Phased plan">
                  <ol className="m-0 grid list-none grid-cols-[repeat(auto-fit,minmax(170px,1fr))] gap-2.5 p-0">
                    {phases.map((p) => (
                      <li
                        key={p.n}
                        className="br-lift br-reveal flex flex-col gap-1.5 rounded-[14px] border border-brand-line bg-[#F8FCF6] p-3.5"
                      >
                        <span className="font-mono text-xs text-brand-link">{p.n}</span>
                        <span className="text-[15px] font-bold">{p.t}</span>
                        <span className="text-[13px] leading-snug text-slate-600">{p.d}</span>
                      </li>
                    ))}
                  </ol>
                </Section>
              </>
            )}
          </article>

          <aside
            aria-label="Semantic Lock"
            className="flex min-w-0 flex-[1_1_360px] flex-col gap-4 lg:max-w-[440px]"
          >
            <div className="flex flex-col gap-2 rounded-3xl bg-brand-navy p-6 text-white">
              <span className="font-mono text-xs text-brand-powder">SEMANTIC LOCK</span>
              <h2 className="m-0 text-2xl font-extrabold tracking-[-0.03em]">
                Boundaries for whoever builds this.
              </h2>
              <p className="m-0 text-sm leading-normal text-[#D4ECEC]">
                Included in the copied brief, so humans and AI builders can’t fill gaps with
                guesses.
              </p>
            </div>
            <LockCard
              tone="green"
              title="Must implement"
              items={lock?.must_implement ?? []}
              empty="Nothing approved yet"
              note="Confirmed and approved items only."
              icon={<StatusIcon status="confirmed" />}
            />
            <LockCard
              tone="red"
              title="Must not implement"
              items={lock?.must_not_implement ?? []}
              empty="No items explicitly rejected yet"
              note="Items you rejected in the review appear here."
              icon={
                <svg
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                  aria-hidden="true"
                >
                  <circle cx="12" cy="12" r="9" />
                  <path d="M5.6 5.6l12.8 12.8" />
                </svg>
              }
            />
            <LockCard
              tone="amber"
              title="Must not decide without approval"
              items={lock?.must_not_decide_without_approval ?? []}
              empty="Nothing waiting"
              icon={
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
                  <rect x="5" y="11" width="14" height="10" rx="2" />
                  <path d="M8 11V8a4 4 0 0 1 8 0v3" />
                </svg>
              }
            />
          </aside>
        </div>

        {brief && (
          <BriefEditor brief={brief} text={text} onText={setText} onCopy={() => void copy()} />
        )}
        <HelpSection />
      </main>
    </div>
  );
}
