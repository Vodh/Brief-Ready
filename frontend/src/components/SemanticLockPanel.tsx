// Semantic Lock: built on the server as a pure function of the reviewed items (E09).

import type { LockEntry, SemanticLock } from "../types";

const GROUPS: { key: keyof SemanticLock; title: string; note: string; style: string }[] = [
  {
    key: "must_implement",
    title: "Must implement",
    note: "Confirmed and approved.",
    style: "ring-emerald-200",
  },
  {
    key: "must_not_implement",
    title: "Must not implement",
    note: "Rejected during review.",
    style: "ring-rose-200",
  },
  {
    key: "must_not_decide_without_approval",
    title: "Must not decide without approval",
    note: "Unclear, missing, deferred or still pending.",
    style: "ring-amber-200",
  },
];

export function SemanticLockPanel({ lock }: { lock: SemanticLock | null }) {
  if (!lock) return <p className="text-sm text-slate-600">The lock is built after analysis.</p>;
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {GROUPS.map((g) => {
        const entries: LockEntry[] = lock[g.key];
        return (
          <section
            key={g.key}
            aria-labelledby={`lock-${g.key}`}
            className={`rounded-2xl bg-white p-5 shadow-sm ring-1 ${g.style}`}
          >
            <h3 id={`lock-${g.key}`} className="font-semibold">
              {g.title} ({entries.length})
            </h3>
            <p className="mb-2 text-xs text-slate-600">{g.note}</p>
            {entries.length === 0 ? (
              <p className="text-sm text-slate-500">Nothing yet.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {entries.map((e) => (
                  <li key={e.item_id}>
                    <span className="font-mono text-xs">{e.item_id}</span> {e.text}
                    <span className="block text-xs text-slate-500">{e.reason}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}
