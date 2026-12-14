// The four screens of the approved design: paste (landing) → analysing → review workspace →
// brief. Each screen draws its own header and backdrop; the shell only switches between them.

import { AnimatePresence, motion, MotionConfig, MotionGlobalConfig } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "./components/ui";
import { AnalysingPage } from "./pages/AnalysingPage";
import { BriefPage } from "./pages/BriefPage";
import { InputPage } from "./pages/InputPage";
import { WorkspacePage } from "./pages/WorkspacePage";
import { SessionProvider, useSession } from "./state/SessionContext";

/** How long "Review ready." stays before the review opens by itself. */
const READY_HOLD_MS = 1600;

function prefersReducedMotion(): boolean {
  return (
    MotionGlobalConfig.skipAnimations === true ||
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true
  );
}

function Notice() {
  const { notice, undo, dismissNotice, busy } = useSession();
  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed bottom-6 left-1/2 z-50 w-[min(92vw,36rem)] -translate-x-1/2"
    >
      <AnimatePresence mode="popLayout">
        {notice && (
          <motion.div
            key={notice.id}
            initial={{ opacity: 0, y: 16, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 8, scale: 0.98, transition: { duration: 0.15 } }}
            transition={{ type: "spring", stiffness: 420, damping: 30 }}
            className={`flex items-center gap-3 rounded-2xl px-4 py-3 text-sm font-medium text-white shadow-xl ${notice.kind === "error" ? "bg-rose-800" : "bg-brand-navy"}`}
          >
            <span className="flex-1">
              {notice.kind === "error" ? "Not done: " : "✓ "}
              {notice.text}
            </span>
            {notice.decisionId && (
              <Button
                size="sm"
                disabled={busy}
                onClick={() => notice.decisionId && undo(notice.decisionId)}
              >
                Undo
              </Button>
            )}
            <button
              type="button"
              className="rounded p-1 text-white/80 hover:text-white"
              onClick={dismissNotice}
              aria-label="Dismiss"
            >
              ✕
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

type Screen = "input" | "analysing" | "review" | "brief";

function Shell() {
  const { session, busy, analyze, reset } = useSession();
  const [analysing, setAnalysing] = useState(false);
  const [ready, setReady] = useState(false);
  const [onBrief, setOnBrief] = useState(false);
  const hold = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => () => clearTimeout(hold.current), []);

  const open = useCallback(() => {
    clearTimeout(hold.current);
    setAnalysing(false);
    setReady(false);
  }, []);

  const start = useCallback(
    async (text: string) => {
      setAnalysing(true);
      setReady(false);
      setOnBrief(false);
      window.scrollTo({ top: 0 });
      const ok = await analyze(text);
      if (!ok) {
        setAnalysing(false);
        return;
      }
      if (prefersReducedMotion()) {
        open();
        return;
      }
      setReady(true);
      hold.current = setTimeout(open, READY_HOLD_MS);
    },
    [analyze, open],
  );

  const home = useCallback(() => {
    clearTimeout(hold.current);
    setAnalysing(false);
    setReady(false);
    setOnBrief(false);
    reset();
    window.scrollTo({ top: 0 });
  }, [reset]);

  const screen: Screen = analysing
    ? "analysing"
    : !session
      ? "input"
      : onBrief
        ? "brief"
        : "review";

  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [screen]);

  return (
    <div className="min-h-dvh">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-white focus:p-2"
      >
        Skip to content
      </a>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={screen}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: { duration: 0.2 } }}
          transition={{ duration: 0.35 }}
        >
          {screen === "input" && <InputPage onAnalyse={(t) => void start(t)} busy={busy} />}
          {screen === "analysing" && (
            <AnalysingPage result={ready ? session : null} onOpen={open} onLogo={home} />
          )}
          {screen === "review" && <WorkspacePage onBrief={() => setOnBrief(true)} onHome={home} />}
          {screen === "brief" && <BriefPage onBack={() => setOnBrief(false)} onHome={home} />}
        </motion.div>
      </AnimatePresence>
      <Notice />
    </div>
  );
}

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <SessionProvider>
        <Shell />
      </SessionProvider>
    </MotionConfig>
  );
}
