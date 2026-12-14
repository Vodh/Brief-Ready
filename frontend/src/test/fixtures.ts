// A real session produced by the backend pipeline on the saved responses for the example request
// (regenerate with the snippet in frontend/README.md if the models change).

import type { ProjectSession, Question } from "../types";
import raw from "./sample-session.json";

const data = raw as unknown as { session: ProjectSession; queue: Question[]; blockers: string[] };

export const SESSION: ProjectSession = data.session;
export const QUEUE: Question[] = data.queue;
export const BLOCKERS: string[] = data.blockers;

export function req(id: string) {
  const r = SESSION.requirements.find((x) => x.id === id);
  if (!r) throw new Error(`no ${id}`);
  return r;
}
