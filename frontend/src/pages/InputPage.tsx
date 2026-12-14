// Screen 1 (approved design, "Main"): the landing page and the paste box. The headline letters fly
// in and assemble, a red line draws, the paste box unfolds from it. The label tiles and the "how it
// works" tiles float on the waves: they surface when they scroll into view, then bob and rock with
// the swell.

import { useEffect, useRef, useState } from "react";
import type { CSSProperties, FormEvent, ReactNode } from "react";

import { FeedbackSection } from "../components/FeedbackSection";
import { HelpSection } from "../components/HelpSection";
import { RED_BUTTON, TopBar } from "../components/TopBar";
import { ArrowIcon, Mountains, Sea, StatusIcon } from "../design/Landscape";
import { HERO_MOUNTAINS, SEA_HOW, SEA_LABELS, SEA_PASTE } from "../design/shapes";
import type { ShapeLayer } from "../design/shapes";
import { EXAMPLE_REQUEST } from "../lib/example";

export const MAX_CHARS = 5000;
const INTRO_KEY = "briefready.intro_seen";

interface Letter {
  c: string;
  cls: string;
  x: number;
  y: number;
  d: string;
}

/** Each letter starts somewhere off to the side and flies into place (design's "fly"). */
function fly(
  word: string,
  start: number,
  step: number,
  pick: (i: number) => { x: number; y: number; d0: number },
): Letter[] {
  return Array.from(word).map((c, k) => {
    const i = start + k;
    const p = pick(i);
    return {
      c,
      cls: ["br-fa", "br-fb", "br-fc"][i % 3] ?? "br-fa",
      x: p.x,
      y: p.y,
      d: (p.d0 + i * step).toFixed(2),
    };
  });
}

const HERO_WORDS = (() => {
  let at = 0;
  return (
    [
      ["IMPROVISE.", "#E63946", false],
      ["ADAPT.", "#1D3557", false],
      ["OVERCOME.", "#457B9D", true],
    ] as const
  ).map(([word, color, syne]) => {
    const letters = fly(word, at, 0.075, (i) => ({
      x: Math.round(Math.sin(i * 1.7) * 260),
      y: Math.round(150 + ((i * 37) % 140)),
      d0: 0.25,
    }));
    at += word.length;
    return { word, color, syne, letters };
  });
})();

const HOW_WORDS = (() => {
  let at = 0;
  return "From vague message to usable brief.".split(" ").map((word) => {
    const letters = fly(word, at, 0.055, (i) => ({
      x: Math.round(Math.cos(i * 2.3) * 300),
      y: -Math.round(300 + ((i * 53) % 170)),
      d0: 0.3,
    }));
    at += word.length;
    return { word, letters };
  });
})();

const TILES = [
  {
    bg: "#E0F0F6",
    clip: "polygon(9% 0, 100% 0, 91% 100%, 0 100%)",
    n: "01",
    t: "Paste one request",
    d: "The original wording is kept exactly as written, beside every result.",
  },
  {
    bg: "#D6EBF3",
    clip: "polygon(0 0, 91% 0, 100% 100%, 9% 100%)",
    n: "02",
    t: "Answer simple questions",
    d: "One at a time, most important first. Vague answers get an easier follow-up.",
  },
  {
    bg: "#C6E2EE",
    clip: "polygon(0 7%, 100% 0, 93% 100%, 5% 93%)",
    n: "03",
    t: "Compare before you choose",
    d: "See what each answer would change: what it settles, adds, or makes unnecessary.",
  },
  {
    bg: "#D0E7F1",
    clip: "polygon(6% 0, 95% 7%, 100% 100%, 0 92%)",
    n: "04",
    t: "Copy the brief",
    d: "An editable brief with a checklist and clear must / must-not boundaries.",
  },
];

const NOTES = [
  {
    status: "confirmed" as const,
    badge: "bg-emerald-100 text-emerald-900",
    label: "Confirmed",
    title: "Explicit and specific",
    text: "Stated clearly by the client, backed by an exact quote.",
    example: "“must go live by 15 January 2027”",
    line: "#16A34A",
    ink: "#14532D",
  },
  {
    status: "unclear" as const,
    badge: "bg-amber-100 text-amber-900",
    label: "Unclear",
    title: "Mentioned, but vague",
    text: "Hedged, conditional or contradictory. Quoted, then questioned.",
    example: "“Maybe a blog later”",
    line: "#EAB308",
    ink: "#713F12",
  },
  {
    status: "missing" as const,
    badge: "bg-rose-100 text-rose-900",
    label: "Missing",
    title: "Never mentioned",
    text: "A decision the project needs, with no supporting statement.",
    example: "Payment model: To be confirmed",
    line: "#DC2626",
    ink: "#7F1D1D",
  },
];

/** Each tile rides the swell a little behind the one before it, so the wave seems to pass along
 *  the row; slightly different periods keep them from moving in lockstep. */
const FLOAT = [
  { delay: -0.2, period: 5.4 },
  { delay: -1.9, period: 5.9 },
  { delay: -3.5, period: 5.1 },
  { delay: -4.6, period: 5.6 },
];

/** A tile floating on the water: it surfaces once (when its section scrolls into view), then
 *  bobs and rocks around its waterline for as long as it is on screen. */
function Floating({
  index,
  row,
  children,
}: {
  index: number;
  /** Where the swipeable row becomes a grid. */
  row: "md" | "lg";
  children: ReactNode;
}) {
  const f = FLOAT[index % FLOAT.length] ?? { delay: 0, period: 5.4 };
  return (
    <li
      className={`br-surface flex w-[82%] max-w-[340px] flex-none snap-center ${row === "md" ? "md:w-auto md:max-w-none" : "lg:w-auto lg:max-w-none"}`}
      style={{ animationDelay: `${(0.15 + index * 0.18).toFixed(2)}s` }}
    >
      <div
        className="br-float flex flex-1"
        style={{ animationDelay: `${f.delay}s`, animationDuration: `${f.period}s` }}
      >
        {children}
      </div>
    </li>
  );
}

/** One layer of a wave band, laid over the bottom of a section (behind or in front of tiles). */
function Water({ layer, height, front }: { layer: ShapeLayer; height: number; front?: boolean }) {
  return (
    <Sea
      layers={[layer]}
      height={height}
      className={`absolute! inset-x-0 bottom-0 ${front ? "pointer-events-none z-[2]" : "z-0"}`}
    />
  );
}

const [LABELS_BACK, LABELS_FRONT] = SEA_LABELS;
const [HOW_BACK, HOW_FRONT] = SEA_HOW;

/** Starts a section's animations once it scrolls into view (or at once without an observer). */
function useGate<T extends Element>() {
  const ref = useRef<T>(null);
  const [go, setGo] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setGo(true);
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setGo(true);
          io.disconnect();
        }
      },
      { rootMargin: "0px 0px -30% 0px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return [ref, go] as const;
}

function Letters({ letters }: { letters: Letter[] }) {
  return (
    <>
      {letters.map((l, i) => (
        <span key={i} className={l.cls} style={{ top: l.y, left: l.x, animationDelay: `${l.d}s` }}>
          {l.c}
        </span>
      ))}
    </>
  );
}

export function InputPage({
  onAnalyse,
  busy,
}: {
  onAnalyse: (text: string) => void;
  busy: boolean;
}) {
  const [text, setText] = useState("");
  const [introSeen] = useState(() => sessionStorage.getItem(INTRO_KEY) === "1");
  const [labelsRef, labelsGo] = useGate<HTMLElement>();
  const [howRef, howGo] = useGate<HTMLElement>();
  const box = useRef<HTMLTextAreaElement>(null);
  const tooLong = text.length > MAX_CHARS;
  const pct = Math.min(100, text.length / 50);

  useEffect(() => {
    sessionStorage.setItem(INTRO_KEY, "1");
  }, []);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (text.trim() && !tooLong && !busy) onAnalyse(text);
  };
  const toPaste = () => {
    document.getElementById("paste")?.scrollIntoView({ block: "start" });
    box.current?.focus({ preventScroll: true });
  };

  return (
    <div
      className={`flex min-h-dvh flex-col font-hand text-[17px] ${introSeen ? "br-intro-seen" : ""}`}
    >
      <TopBar
        onLogo={() => window.scrollTo({ top: 0 })}
        nav={
          <nav
            aria-label="Main"
            className="br-nav flex flex-wrap gap-7 font-sans text-sm font-medium"
          >
            <a href="#how" className="text-slate-900">
              How it works
            </a>
            <a href="#labels" className="text-slate-900">
              Labels
            </a>
          </nav>
        }
        actions={
          <button type="button" onClick={toPaste} className={`${RED_BUTTON} font-sans`}>
            Start a review
          </button>
        }
      />

      <main id="main" className="flex-1">
        {/* Hero: floating squares, three drifting mountain ranges, the flying headline. */}
        <section
          id="top"
          className="relative overflow-hidden px-6 pt-16 pb-16 sm:px-8 sm:pt-[88px] sm:pb-[72px]"
          style={{ background: "linear-gradient(180deg, #F1FAEE 0%, #E4F3F0 55%, #CBE8E9 100%)" }}
        >
          <div aria-hidden="true" className="pointer-events-none absolute inset-0">
            <div
              className="br-fl"
              style={
                {
                  left: "5%",
                  top: "14%",
                  width: 96,
                  height: 96,
                  background: "#BBF7D0",
                  opacity: 0.55,
                  "--r": "-12deg",
                  "--d": "7s",
                } as CSSProperties
              }
            />
            <div
              className="br-fl"
              style={
                {
                  right: "6%",
                  top: "10%",
                  width: 84,
                  height: 84,
                  background: "#FEF08A",
                  opacity: 0.6,
                  "--r": "14deg",
                  "--d": "10s",
                } as CSSProperties
              }
            />
            <div
              className="br-fl"
              style={
                {
                  right: "15%",
                  top: "34%",
                  width: 58,
                  height: 58,
                  background: "#FECACA",
                  opacity: 0.55,
                  "--r": "-8deg",
                  "--d": "11s",
                } as CSSProperties
              }
            />
            <Mountains layers={HERO_MOUNTAINS} />
          </div>
          <div className="br-rise relative mx-auto flex max-w-[920px] flex-col items-center gap-[22px] text-center">
            <h1
              className="br-gulp m-0 text-[clamp(34px,9.5vw,72px)] leading-[1.12] font-bold tracking-[-0.02em]"
              aria-label="Improvise. Adapt. Overcome."
            >
              <span aria-hidden="true">
                {HERO_WORDS.map((w) => (
                  <span
                    key={w.word}
                    className={
                      w.syne
                        ? "mx-auto mt-1 block font-syne text-[0.8em] font-extrabold tracking-[0.01em] whitespace-nowrap sm:text-[1.12em]"
                        : "block whitespace-nowrap sm:mr-[0.28em] sm:inline-block"
                    }
                    style={{ color: w.color }}
                  >
                    <Letters letters={w.letters} />
                  </span>
                ))}
              </span>
            </h1>
            <div
              aria-hidden="true"
              className="br-seam h-[3px] w-[440px] max-w-[80%] rounded bg-brand-red"
            />
            <p className="max-w-2xl text-lg text-slate-800">
              Paste one vague client request. Get the requirements, the questions worth asking, and
              a brief nobody has to guess from.
            </p>
          </div>
        </section>

        {/* The paste box unfolds from the red line. */}
        <section
          id="paste"
          className="relative z-[3] scroll-mt-20 bg-brand-powder px-5 pb-14 sm:px-8"
        >
          <form
            onSubmit={submit}
            className="br-unfold mx-auto flex max-w-[920px] flex-col overflow-hidden rounded-3xl border border-white/90 bg-[rgba(241,250,238,0.82)] shadow-[0_30px_60px_-34px_rgba(29,53,87,0.45)] backdrop-blur-md"
          >
            <div aria-hidden="true" className="grid h-1 grid-cols-[2fr_1fr_1fr]">
              <span className="bg-brand-red" />
              <span className="bg-brand-powder" />
              <span className="bg-brand-cerulean" />
            </div>
            <div className="flex flex-col gap-4 px-5 pt-6 pb-7 sm:px-[30px]">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-3.5">
                  <span className="grid size-[46px] flex-none place-items-center rounded-[14px] bg-brand-red">
                    <svg
                      width="22"
                      height="22"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="#fff"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <rect x="6" y="4" width="12" height="17" rx="2" />
                      <path d="M9 4V3h6v1M9 10h6M9 14h6M9 18h3" />
                    </svg>
                  </span>
                  <div className="flex flex-col gap-1">
                    <label
                      htmlFor="request"
                      className="font-display text-[22px] leading-tight font-bold text-slate-900"
                    >
                      Paste the client’s request
                    </label>
                    <span className="font-sans text-sm text-brand-link">
                      An email, chat message or call notes. One request at a time.
                    </span>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 font-sans">
                  <button
                    type="button"
                    onClick={() => setText(EXAMPLE_REQUEST)}
                    disabled={busy}
                    className="br-btn rounded-full px-3 py-1.5 text-sm font-semibold text-brand-link hover:bg-white/70 hover:text-slate-900"
                  >
                    ✨ Try the example
                  </button>
                  <span
                    id="request-count"
                    className={`rounded-full border bg-white px-3 py-1.5 font-mono text-xs ${tooLong ? "border-rose-300 text-rose-900" : "border-slate-300 text-slate-900"}`}
                  >
                    {text.length.toLocaleString()} / {MAX_CHARS.toLocaleString()}
                    {tooLong && <span> · too long: please shorten it</span>}
                  </span>
                </div>
              </div>
              <div className="flex flex-col gap-2">
                <textarea
                  id="request"
                  ref={box}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  placeholder="e.g. “We want an online platform for our college tech fest…”"
                  aria-describedby="request-count"
                  aria-invalid={tooLong}
                  className="min-h-[190px] w-full resize-y rounded-2xl border-[1.5px] border-slate-300 bg-white px-5 py-[18px] font-sans text-base leading-[1.65] text-slate-900 transition-[border-color,box-shadow] duration-300 placeholder:text-slate-500 focus:border-brand-link focus:shadow-[0_0_0_4px_rgba(69,123,157,0.18)] focus:outline-none"
                />
                <div aria-hidden="true" className="h-1 overflow-hidden rounded-full bg-[#D3E8E9]">
                  <div
                    className="h-full rounded-full transition-[width,background-color] duration-500"
                    style={{ width: `${pct}%`, background: pct > 90 ? "#E63946" : "#457B9D" }}
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-end gap-4">
                <div className="flex flex-wrap items-center gap-2.5 font-sans">
                  {text.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setText("")}
                      className="br-btn min-h-12 rounded-full border-[1.5px] border-slate-300 bg-white px-[18px] py-3 text-[15px] font-semibold text-slate-900"
                    >
                      Clear
                    </button>
                  )}
                  <button
                    type="submit"
                    disabled={busy || !text.trim() || tooLong}
                    aria-busy={busy}
                    className={`${RED_BUTTON} min-h-12 px-[26px] py-[13px] text-base font-bold`}
                  >
                    {busy ? "Analysing…" : "Analyse request"}
                    <ArrowIcon />
                  </button>
                </div>
              </div>
            </div>
          </form>
        </section>
        <Sea layers={SEA_PASTE} height={140} className="-mt-px bg-brand-powder" />

        {/* Labels: three tiles floating on the waves. On phones they sit side by side in a
            swipeable row, so every tile stays on the water. */}
        <section
          id="labels"
          ref={labelsRef}
          className={`br-gate ${labelsGo ? "br-go" : ""} relative scroll-mt-20 overflow-hidden bg-brand-powder px-5 pt-6 sm:px-8`}
        >
          <div className="relative z-[1] mx-auto flex max-w-[1200px] flex-col gap-6">
            <div className="flex flex-col gap-2.5 text-center">
              <h2 className="br-reveal m-0 text-[clamp(28px,4vw,40px)] leading-tight font-bold tracking-[-0.02em] text-slate-900">
                Every line gets a label. Every label has evidence.
              </h2>
              <p className="m-0 text-[17px] text-slate-900">
                Three statuses, always shown with a word and an icon, never colour alone.
              </p>
            </div>
            <ul className="br-raft -mx-5 m-0 flex list-none snap-x snap-mandatory gap-4 overflow-x-auto px-5 pt-8 pb-[32px] md:mx-0 md:grid md:grid-cols-3 md:gap-6 md:overflow-visible md:px-0">
              {NOTES.map((n, i) => (
                <Floating key={n.label} index={i} row="md">
                  <div
                    className="br-tile flex flex-1 flex-col gap-3.5 rounded-[22px] bg-white px-6 pt-6 pb-14 shadow-[0_22px_40px_-24px_rgba(29,53,87,0.55)] ring-1 ring-white"
                    style={{ borderTop: `6px solid ${n.line}` }}
                  >
                    <span
                      className={`inline-flex items-center gap-1.5 self-start rounded-full px-3 py-[5px] font-sans text-[13px] font-bold ${n.badge}`}
                    >
                      <StatusIcon status={n.status} />
                      {n.label}
                    </span>
                    <h3 className="m-0 text-[21px] leading-tight font-bold text-slate-900">
                      {n.title}
                    </h3>
                    <p className="m-0 text-[15px] leading-normal text-[#2F5A75]">{n.text}</p>
                    <code
                      className="rounded-lg px-3 py-2.5 font-mono text-[13px]"
                      style={{
                        background: "rgba(168,218,220,0.25)",
                        borderLeft: `3px solid ${n.line}`,
                        color: n.ink,
                      }}
                    >
                      {n.example}
                    </code>
                  </div>
                </Floating>
              ))}
            </ul>
          </div>
          {LABELS_BACK && <Water layer={LABELS_BACK} height={110} />}
          {LABELS_FRONT && <Water layer={LABELS_FRONT} height={110} front />}
        </section>

        {/* How it works: the heading's letters fly in, then four tiles surface and float. */}
        <section
          id="how"
          ref={howRef}
          className={`br-gate ${howGo ? "br-go" : ""} relative scroll-mt-20 overflow-hidden bg-brand-cerulean px-5 pt-10 sm:px-8`}
        >
          <div className="relative z-[1] mx-auto flex max-w-[1200px] flex-col gap-6">
            <h2
              className="m-0 text-center text-[clamp(28px,4vw,40px)] leading-tight font-bold tracking-[-0.02em] text-white"
              aria-label="From vague message to usable brief."
            >
              <span aria-hidden="true">
                {HOW_WORDS.map((w) => (
                  <span
                    key={w.word}
                    className="mr-[0.3em] inline-block whitespace-nowrap last:mr-0"
                  >
                    <Letters letters={w.letters} />
                  </span>
                ))}
              </span>
            </h2>
            <ol className="br-raft -mx-5 m-0 flex list-none snap-x snap-mandatory gap-4 overflow-x-auto px-5 pt-8 pb-[22px] lg:mx-0 lg:grid lg:grid-cols-4 lg:overflow-visible lg:px-0">
              {TILES.map((t, i) => (
                <Floating key={t.n} index={i} row="lg">
                  {/* The shadow sits on a wrapper: a clip-path would cut it off. */}
                  <div className="flex flex-1 drop-shadow-[0_14px_14px_rgba(29,53,87,0.32)]">
                    <div
                      className="br-tile flex flex-1 flex-col gap-2.5 px-[38px] pt-7 pb-12"
                      style={{ background: t.bg, clipPath: t.clip }}
                    >
                      <span className="self-start rounded-full bg-brand-button px-2.5 py-1 font-mono text-[13px] font-medium text-white">
                        {t.n}
                      </span>
                      <h3 className="m-0 text-[19px] leading-tight font-bold text-slate-900">
                        {t.t}
                      </h3>
                      <p className="m-0 text-sm leading-normal text-[#2C5F7C]">{t.d}</p>
                    </div>
                  </div>
                </Floating>
              ))}
            </ol>
          </div>
          {HOW_BACK && <Water layer={HOW_BACK} height={90} />}
          {HOW_FRONT && <Water layer={HOW_FRONT} height={90} front />}
        </section>

        {/* Feedback: a link to the team's Google Form (hidden when none is set). */}
        <FeedbackSection />
      </main>

      <footer className="bg-brand-navy px-5 pt-8 pb-10 font-sans text-brand-powder sm:px-8">
        <div className="mx-auto flex max-w-[1200px] flex-col gap-6">
          <HelpSection />
          <p className="text-sm">
            <strong className="text-white">AI reads. Code checks. People decide.</strong> Quotes are
            checked against your original text, and AI suggestions are never treated as client
            decisions.
          </p>
        </div>
      </footer>
    </div>
  );
}
