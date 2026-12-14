// Session state for the workspace. The server owns the truth: every change goes through the API,
// and the returned session replaces the local copy. Nothing is decided in the browser.

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { api, ApiError } from "../api/client";
import type { ProjectSession, Question, ReviewResult } from "../types";

const STORAGE_KEY = "briefready.session_id";

export interface Notice {
  id: number;
  kind: "success" | "error";
  text: string;
  decisionId?: string; // offered as "Undo"
}

interface SessionState {
  session: ProjectSession | null;
  blockers: string[];
  queue: Question[];
  busy: boolean;
  /** Scenario cards are being prepared in the background (one AI call per session). */
  scenariosLoading: boolean;
  notice: Notice | null;
  /** Bumped after every change so views like the brief can refetch. */
  version: number;
}

interface SessionApi extends SessionState {
  analyze: (text: string) => Promise<boolean>;
  run: (label: string, call: (id: string) => Promise<ReviewResult>) => Promise<boolean>;
  undo: (decisionId: string) => Promise<boolean>;
  /** Approve several items, one decision each (each can be undone from the history). */
  approveMany: (ids: string[]) => Promise<boolean>;
  dismissNotice: () => void;
  reset: () => void;
}

const Ctx = createContext<SessionApi | null>(null);

let noticeSeq = 0;

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>({
    session: null,
    blockers: [],
    queue: [],
    busy: false,
    scenariosLoading: false,
    notice: null,
    version: 0,
  });

  const say = useCallback((kind: Notice["kind"], text: string, decisionId?: string) => {
    noticeSeq += 1;
    setState((s) => ({ ...s, notice: { id: noticeSeq, kind, text, decisionId } }));
  }, []);

  // Scenario cards are part of the guided flow, so they are prepared right after the analysis,
  // in the background: the questions are usable at once. Only scenario fields are merged in, so
  // an answer given meanwhile is never overwritten. Failing quietly is fine: cards are optional.
  const prepareScenarios = useCallback(async (session: ProjectSession) => {
    if (session.scenarios.length > 0 || "scenarios" in session.prompt_versions) return;
    setState((s) => ({ ...s, scenariosLoading: true }));
    try {
      const r = await api.offerScenarios(session.session_id);
      setState((s) =>
        s.session?.session_id === r.session.session_id
          ? {
              ...s,
              session: {
                ...s.session,
                scenarios: r.session.scenarios,
                prompt_versions: { ...s.session.prompt_versions, ...r.session.prompt_versions },
                notices: r.session.notices,
                used_saved_responses:
                  s.session.used_saved_responses || r.session.used_saved_responses,
              },
            }
          : s,
      );
    } catch {
      // optional step: the questions work without it
    } finally {
      setState((s) => ({ ...s, scenariosLoading: false }));
    }
  }, []);

  const load = useCallback(
    async (session: ProjectSession) => {
      const q = await api.questions(session.session_id);
      sessionStorage.setItem(STORAGE_KEY, session.session_id);
      setState((s) => ({
        ...s,
        session,
        blockers: q.blockers,
        queue: q.queue,
        version: s.version + 1,
      }));
      void prepareScenarios(session);
    },
    [prepareScenarios],
  );

  // Restore the session after a page reload (in-memory on the server; it may have expired).
  useEffect(() => {
    const id = sessionStorage.getItem(STORAGE_KEY);
    if (!id) return;
    api
      .session(id)
      .then(load)
      .catch(() => sessionStorage.removeItem(STORAGE_KEY));
  }, [load]);

  const analyze = useCallback(
    async (text: string) => {
      setState((s) => ({ ...s, busy: true, notice: null }));
      try {
        await load(await api.analyze(text));
        return true;
      } catch (err) {
        say("error", err instanceof ApiError ? err.message : String(err));
        return false;
      } finally {
        setState((s) => ({ ...s, busy: false }));
      }
    },
    [load, say],
  );

  const apply = useCallback(
    async (label: string, call: (id: string) => Promise<ReviewResult>, undoable: boolean) => {
      const id = state.session?.session_id;
      if (!id) return false;
      setState((s) => ({ ...s, busy: true }));
      try {
        const result = await call(id);
        setState((s) => ({
          ...s,
          session: result.session,
          blockers: result.blockers,
          queue: result.queue,
          version: s.version + 1,
        }));
        const decided = undoable ? result.decision_id : null; // null: nothing was decided
        say("success", decided ? `${label} (${decided}).` : `${label}.`, decided ?? undefined);
        return true;
      } catch (err) {
        say("error", err instanceof ApiError ? err.message : String(err));
        return false;
      } finally {
        setState((s) => ({ ...s, busy: false }));
      }
    },
    [state.session?.session_id, say],
  );

  const run = useCallback(
    (label: string, call: (id: string) => Promise<ReviewResult>) => apply(label, call, true),
    [apply],
  );

  const undo = useCallback(
    (decisionId: string) => apply(`Undid ${decisionId}`, (id) => api.revert(id, decisionId), false),
    [apply],
  );

  const approveMany = useCallback(
    async (ids: string[]) => {
      const id = state.session?.session_id;
      if (!id || ids.length === 0) return false;
      setState((s) => ({ ...s, busy: true }));
      let last: ReviewResult | null = null;
      let done = 0;
      try {
        for (const target of ids) {
          last = await api.decide(id, { action: "approve", target_id: target });
          done += 1;
        }
        say(
          "success",
          `Approved ${done} item${done === 1 ? "" : "s"}. Undo any of them in History.`,
        );
        return true;
      } catch (err) {
        const why = err instanceof ApiError ? err.message : String(err);
        say("error", done ? `Approved ${done}, then stopped: ${why}` : why);
        return false;
      } finally {
        const result = last;
        setState((s) =>
          result
            ? {
                ...s,
                busy: false,
                session: result.session,
                blockers: result.blockers,
                queue: result.queue,
                version: s.version + 1,
              }
            : { ...s, busy: false },
        );
      }
    },
    [state.session?.session_id, say],
  );

  const reset = useCallback(() => {
    sessionStorage.removeItem(STORAGE_KEY);
    setState((s) => ({ ...s, session: null, blockers: [], queue: [], notice: null }));
  }, []);

  const dismissNotice = useCallback(() => setState((s) => ({ ...s, notice: null })), []);

  const value = useMemo(
    () => ({ ...state, analyze, run, undo, approveMany, reset, dismissNotice }),
    [state, analyze, run, undo, approveMany, reset, dismissNotice],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useSession(): SessionApi {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useSession must be used inside <SessionProvider>");
  return ctx;
}
