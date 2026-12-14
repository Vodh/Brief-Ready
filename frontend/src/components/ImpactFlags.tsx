// What needs attention because of a decision: items flagged after an answer changed, and
// unresolved conflicts. Flags only: nothing was deleted. A person settles a conflict by
// answering, rejecting one side, or deciding both can stand (a reversible decision).

import { api } from "../api/client";
import { useSession } from "../state/SessionContext";
import type { Conflict, RequirementRecord } from "../types";
import { Button } from "./ui";

interface Props {
  requirements: RequirementRecord[];
  conflicts: Conflict[];
  onSelect: (id: string) => void;
  onSelectQuestion?: (id: string) => void;
}

export function ImpactFlags({ requirements, conflicts, onSelect, onSelectQuestion }: Props) {
  const { run, busy } = useSession();
  const flagged = requirements.filter((r) => r.flags.includes("impact_review"));
  const open = conflicts.filter((c) => !c.resolved);
  if (flagged.length === 0 && open.length === 0) return null;

  const link = (id: string) => {
    const isQuestion = id.startsWith("Q-");
    if (isQuestion && !onSelectQuestion) return <span className="font-mono">{id}</span>;
    return (
      <button
        type="button"
        className="font-mono underline underline-offset-2"
        onClick={() => (isQuestion ? onSelectQuestion?.(id) : onSelect(id))}
      >
        {id}
        {isQuestion && <span className="sr-only"> (question)</span>}
      </button>
    );
  };

  return (
    <section
      aria-labelledby="impact-title"
      className="rounded-lg bg-rose-50 p-4 text-sm ring-1 ring-rose-200"
    >
      <h2 id="impact-title" className="font-semibold text-rose-900">
        Needs attention
      </h2>
      <ul className="mt-2 list-disc space-y-2 pl-5">
        {open.map((c) => {
          const fromAnswer = c.item_ids.some((id) => id.startsWith("Q-"));
          return (
            <li key={c.id}>
              <strong>{c.id}</strong>: {c.description} Involves:{" "}
              {c.item_ids.map((id, i) => (
                <span key={id}>
                  {i > 0 && ", "}
                  {link(id)}
                </span>
              ))}
              .{" "}
              {fromAnswer
                ? "Check the answer with the client, or reject the item it contradicts."
                : "Answer the linked question or reject one of them."}{" "}
              <Button
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() =>
                  run(`${c.id} marked as not a conflict`, (id) => api.dismissConflict(id, c.id))
                }
              >
                Both can stand
              </Button>
            </li>
          );
        })}
        {flagged.map((r) => (
          <li key={r.id}>
            {link(r.id)} depends on an answer that changed. Check it, then approve it again.
          </li>
        ))}
      </ul>
    </section>
  );
}
