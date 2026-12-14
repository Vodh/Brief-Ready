// Typed fetch wrapper for the BriefReady API. Keys never reach the browser: every AI call
// happens on the server (backend/app/llm), and the browser only talks to /api.

import type {
  AnswerBody,
  Brief,
  DecisionBody,
  Health,
  ProjectSession,
  QuestionOp,
  QuestionQueue,
  ReviewResult,
  WhatIf,
  WhatIfOutcome,
} from "../types";

const BASE: string = import.meta.env.VITE_API_BASE ?? "";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

interface ValidationIssue {
  loc?: (string | number)[];
  msg?: string;
}

/** FastAPI returns {detail: string} for our errors and {detail: [...]} for invalid bodies. */
export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return (detail as ValidationIssue[])
      .map((d) => [d.loc?.slice(1).join("."), d.msg].filter(Boolean).join(": "))
      .join("; ");
  }
  if (status === 0) return "The BriefReady server could not be reached. Is the backend running?";
  return `Request failed (HTTP ${status}).`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, errorMessage(0, null));
  }
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, errorMessage(res.status, body));
  return body as T;
}

const post = <T>(path: string, body?: unknown): Promise<T> =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

const enc = encodeURIComponent;

export const api = {
  health: () => request<Health>("/api/health"),
  analyze: (text: string) => post<ProjectSession>("/api/analyze", { text }),
  session: (id: string) => request<ProjectSession>(`/api/sessions/${enc(id)}`),
  questions: (id: string) => request<QuestionQueue>(`/api/sessions/${enc(id)}/questions`),
  decide: (id: string, body: DecisionBody) =>
    post<ReviewResult>(`/api/sessions/${enc(id)}/decisions`, body),
  revert: (id: string, decisionId: string) =>
    post<ReviewResult>(`/api/sessions/${enc(id)}/decisions/${enc(decisionId)}/revert`),
  answer: (id: string, questionId: string, body: AnswerBody) =>
    post<ReviewResult>(`/api/sessions/${enc(id)}/questions/${enc(questionId)}/answer`, body),
  questionOp: (id: string, op: QuestionOp) =>
    post<ReviewResult>(`/api/sessions/${enc(id)}/questions`, op),
  brief: (id: string) => request<Brief>(`/api/sessions/${enc(id)}/brief`),
  // Phase 7 improvements. Generating is an AI suggestion; choosing is a reversible decision.
  interpret: (id: string, reqId: string) =>
    post<ReviewResult>(`/api/sessions/${enc(id)}/interpretations/${enc(reqId)}`),
  chooseReading: (id: string, reqId: string, optionId: string) =>
    post<ReviewResult>(`/api/sessions/${enc(id)}/interpretations/${enc(reqId)}/choose`, {
      option_id: optionId,
    }),
  offerScenarios: (id: string) => post<ReviewResult>(`/api/sessions/${enc(id)}/scenarios`),
  chooseResponse: (id: string, scenarioId: string, responseId: string) =>
    post<ReviewResult>(`/api/sessions/${enc(id)}/scenarios/${enc(scenarioId)}/choose`, {
      response_id: responseId,
    }),
  // What-if explorer: previews only. Nothing is recorded and no AI is called.
  whatIf: (id: string, questionId: string) =>
    request<WhatIf>(`/api/sessions/${enc(id)}/questions/${enc(questionId)}/what-if`),
  whatIfAnswer: (id: string, questionId: string, body: AnswerBody) =>
    post<WhatIfOutcome>(`/api/sessions/${enc(id)}/questions/${enc(questionId)}/what-if`, body),
  scenarioWhatIf: (id: string, scenarioId: string) =>
    request<WhatIf>(`/api/sessions/${enc(id)}/scenarios/${enc(scenarioId)}/what-if`),
  dismissConflict: (id: string, conflictId: string, note?: string) =>
    post<ReviewResult>(`/api/sessions/${enc(id)}/conflicts/${enc(conflictId)}/dismiss`, { note }),
};
