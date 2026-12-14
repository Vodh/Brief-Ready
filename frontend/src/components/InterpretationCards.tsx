// Parallel Reality (Improvement 1): two or three ways to read one item's wording, side by side.
// The readings are AI suggestions. Only a person's choice (after asking the client) changes the
// item, and that choice is a reversible decision (Undo, or History).

import { api } from "../api/client";
import { SOURCE_LABEL } from "../lib/labels";
import { useSession } from "../state/SessionContext";
import type { Interpretation, RequirementRecord } from "../types";
import { Button, Chip } from "./ui";

interface Props {
  r: RequirementRecord;
  interpretation: Interpretation | undefined;
}

export function InterpretationCards({ r, interpretation }: Props) {
  const { run, busy } = useSession();

  if (!interpretation) {
    return (
      <div className="space-y-2 text-sm">
        <p>
          See how “{r.quote}” could be read in different ways, so you can ask the client which one
          they mean. This uses one AI call; the readings are suggestions only.
        </p>
        <Button
          size="sm"
          variant="primary"
          disabled={busy}
          aria-busy={busy}
          onClick={() =>
            run(`Possible meanings for ${r.id} added`, (id) => api.interpret(id, r.id))
          }
        >
          {busy ? "Asking the AI…" : "Show possible meanings"}
        </Button>
      </div>
    );
  }

  const chosen = interpretation.chosen_option_id;
  return (
    <section aria-label={`Possible meanings of ${r.id}`} className="space-y-2">
      <p className="text-sm">
        Possible meanings of <q className="italic">{r.quote}</q>{" "}
        <Chip tone={chosen ? "slate" : "amber"}>{SOURCE_LABEL[interpretation.source_type]}</Chip>
      </p>
      <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {interpretation.options.map((o) => {
          const isChosen = o.id === chosen;
          return (
            <li
              key={o.id}
              className={`flex flex-col gap-2 rounded-lg bg-white p-3 text-sm ring-1 ${isChosen ? "ring-2 ring-emerald-600" : "ring-slate-200"}`}
            >
              <h4 className="font-semibold">
                <span className="font-mono text-xs text-slate-500">{o.id}</span> {o.label}
                {isChosen && <span className="ml-1 text-emerald-800">✓ Chosen</span>}
              </h4>
              <p>{o.description}</p>
              {o.consequences.length > 0 && (
                <div>
                  <p className="text-xs font-medium text-slate-600">What this would mean</p>
                  <ul className="list-disc pl-5 text-xs text-slate-700">
                    {o.consequences.map((c) => (
                      <li key={c}>{c}</li>
                    ))}
                  </ul>
                </div>
              )}
              {o.follow_up && (
                <p className="text-xs text-slate-600">Follow-up if chosen: {o.follow_up}</p>
              )}
              {!chosen && (
                <Button
                  size="sm"
                  className="mt-auto self-start"
                  disabled={busy}
                  onClick={() =>
                    run(`${r.id}: client means “${o.label}”`, (id) =>
                      api.chooseReading(id, r.id, o.id),
                    )
                  }
                >
                  The client means this
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      <p className="text-xs text-slate-600">
        {chosen
          ? "The chosen meaning is now part of the item. Undo it from History to choose again."
          : "Choose only after the client has told you which one they mean."}
      </p>
    </section>
  );
}
