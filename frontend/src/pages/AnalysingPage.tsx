// Screen 2 (approved design, "Analysing"): layered rose and blue mountains and a tile that
// assembles from flying pieces. The server sends no progress, so the steps light up on a timer to
// say what happens, the last one waits for the answer, and the counts appear only once they are
// real (from the returned session).

import { useEffect, useState } from "react";

import { RED_BUTTON, TopBar } from "../components/TopBar";
import { ArrowIcon, Mountains } from "../design/Landscape";
import { LOADING_MOUNTAINS } from "../design/shapes";
import type { ProjectSession } from "../types";

const STEPS = [
  { t: "Extracting requirements", d: "Features, deliverables, constraints, deadlines" },
  { t: "Validating quotes", d: "Exact spans checked against the original text" },
  { t: "Checking decision areas", d: "Areas nobody mentioned become Missing items" },
  { t: "Ranking questions", d: "Impact × risk × dependencies ÷ effort" },
];

function facts(s: ProjectSession): string[] {
  const quoted = s.requirements.filter((r) => r.quote !== null).length;
  const missing = s.requirements.filter((r) => r.status === "missing").length;
  const open = s.questions.filter((q) => q.state === "open").length;
  return [
    `${s.requirements.length} found`,
    `${quoted} / ${quoted} exact`,
    `${missing} missing`,
    `${open} questions`,
  ];
}

export function AnalysingPage({
  result,
  onOpen,
  onLogo,
}: {
  /** The analysed session once it has arrived; null while the analysis runs. */
  result: ProjectSession | null;
  onOpen: () => void;
  onLogo: () => void;
}) {
  const [step, setStep] = useState(0);
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const boot = setTimeout(() => {
      timer = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 1300);
    }, 1900);
    let timer: ReturnType<typeof setInterval> | undefined;
    const clock = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => {
      clearTimeout(boot);
      clearInterval(timer);
      clearInterval(clock);
    };
  }, []);

  const finished = result !== null;
  const done = finished ? STEPS.length : step;
  const meta = result ? facts(result) : [];
  const pct = finished ? 100 : Math.round((step / STEPS.length) * 100);

  return (
    <div
      className="relative flex min-h-dvh flex-col overflow-hidden"
      style={{ background: "linear-gradient(180deg, #F1FAEE 0%, #E4F3F0 55%, #CBE8E9 100%)" }}
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <Mountains layers={LOADING_MOUNTAINS} />
      </div>
      <TopBar wide onLogo={onLogo} />

      <main
        id="main"
        className="relative z-[2] flex flex-1 flex-col items-center gap-8 px-5 pt-16 pb-[220px] sm:px-8"
      >
        <div className="br-asm flex w-full max-w-[1180px] flex-col overflow-hidden rounded-3xl border border-white/90 bg-[rgba(241,250,238,0.85)] shadow-[0_30px_70px_-34px_rgba(29,53,87,0.45)] backdrop-blur-md">
          <div
            aria-hidden="true"
            className="br-pc br-pt grid h-1 grid-cols-[2fr_1fr_1fr]"
            style={{ animationDelay: ".25s" }}
          >
            <span className="bg-brand-red" />
            <span className="bg-brand-powder" />
            <span className="bg-brand-cerulean" />
          </div>
          <div className="flex flex-col gap-6 px-6 pt-8 pb-8 sm:px-9 lg:px-12 lg:pt-10 lg:pb-10">
            <div className="br-pc br-pt flex flex-col gap-2" style={{ animationDelay: ".35s" }}>
              <h1
                className="m-0 text-[30px] font-bold tracking-[-0.02em] lg:text-[36px]"
                aria-live="polite"
              >
                {finished ? "Review ready." : "Analysing your request…"}
              </h1>
              <p className="m-0 text-base text-brand-link">
                The model proposes. Our validator checks every quote against your original text.
              </p>
            </div>
            <div
              role="progressbar"
              aria-label="Analysis progress"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={pct}
              className="br-track br-pc br-pl"
              style={{ animationDelay: ".5s" }}
            >
              <div className="br-bar" style={{ width: `${Math.max(pct, 6)}%` }}>
                {!finished && <span className="br-tip" />}
              </div>
            </div>
            <ol className="m-0 grid list-none grid-cols-1 gap-2.5 p-0 lg:grid-cols-2">
              {STEPS.map((s, i) => {
                const isDone = i < done;
                const active = !finished && i === step;
                return (
                  <li
                    key={s.t}
                    className={`br-pc ${i % 2 ? "br-pr" : "br-pl"} flex items-center gap-3.5 rounded-[14px] border px-4 py-3.5 transition-colors duration-300`}
                    style={{
                      animationDelay: `${(0.65 + i * 0.13).toFixed(2)}s`,
                      background: active ? "#E3F2F3" : "#fff",
                      borderColor: active ? "#457B9D" : "#E3EFEF",
                    }}
                  >
                    {isDone ? (
                      <span className="br-tick grid size-7 flex-none place-items-center rounded-full bg-brand-cerulean">
                        <svg
                          width="14"
                          height="14"
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="#fff"
                          strokeWidth="3"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          aria-hidden="true"
                        >
                          <path d="M5 12l5 5 9-10" />
                        </svg>
                      </span>
                    ) : active ? (
                      <span className="br-spin box-border size-7 flex-none rounded-full border-[3px] border-brand-powder border-t-brand-link" />
                    ) : (
                      <span className="box-border size-7 flex-none rounded-full border-2 border-slate-300" />
                    )}
                    <span className="flex flex-1 flex-col gap-0.5">
                      <span className="text-[15px] font-semibold">{s.t}</span>
                      <span className="text-[13px] text-slate-600">{s.d}</span>
                    </span>
                    <span className="font-mono text-xs text-slate-600">
                      {isDone && meta[i] ? meta[i] : active ? "working…" : ""}
                      <span className="sr-only">
                        {isDone ? " (done)" : active ? "" : " (waiting)"}
                      </span>
                    </span>
                  </li>
                );
              })}
            </ol>
            <div
              className="br-pc br-pb flex flex-wrap items-center justify-between gap-3"
              style={{ animationDelay: "1.25s" }}
            >
              <p className="m-0 text-sm text-slate-600">
                {finished
                  ? `Done in ${seconds}s.`
                  : `${seconds}s · usually 10–40 seconds, up to a minute on a free AI plan.`}
              </p>
              {finished && (
                <button type="button" onClick={onOpen} className={`${RED_BUTTON} br-tick`}>
                  Open review
                  <ArrowIcon />
                </button>
              )}
            </div>
          </div>
        </div>

        <div
          aria-hidden="true"
          className="grid w-full max-w-[1180px] grid-cols-1 gap-4 opacity-85 sm:grid-cols-3"
        >
          {[
            ["40%", "85%", "70%"],
            ["55%", "100%", "90%"],
            ["35%", "100%", "100%"],
          ].map((w, i) => (
            <div
              key={i}
              className="br-pc br-pb flex flex-col gap-3 rounded-[18px] border border-white/90 bg-white/75 p-5"
              style={{ animationDelay: "1.4s" }}
            >
              <div className="br-sk h-3.5" style={{ width: w[0] }} />
              <div className="br-sk" style={{ height: i === 2 ? 44 : i === 1 ? 28 : 10 }} />
              <div
                className="br-sk"
                style={{ height: i === 2 ? 44 : i === 1 ? 28 : 10, width: w[1] }}
              />
              {i < 2 && (
                <div className="br-sk" style={{ height: i === 1 ? 28 : 10, width: w[2] }} />
              )}
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}
