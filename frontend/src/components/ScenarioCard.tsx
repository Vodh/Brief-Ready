// Scenario-based clarification (Improvement 2). A concrete situation is easier for a client to
// answer than an abstract rule. The cards come from a curated bank; the AI only rewords them
// (and may propose one extra). The client's chosen response becomes a business rule.

import { useState } from "react";

import { api } from "../api/client";
import { humanize } from "../lib/labels";
import { useSession } from "../state/SessionContext";
import type { Scenario } from "../types";
import { Button, Chip } from "./ui";

export function ScenarioCard({
  scenario: s,
  onSelectItem,
}: {
  scenario: Scenario;
  onSelectItem: (id: string) => void;
}) {
  const { run, busy } = useSession();
  const [pick, setPick] = useState("");
  const chosen = s.responses.find((r) => r.id === s.chosen_response_id);

  return (
    <article
      aria-labelledby={`${s.id}-title`}
      className="space-y-3 rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200"
    >
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
        <span className="font-mono">{s.id}</span>
        <Chip tone={s.origin === "llm" ? "amber" : "slate"}>
          {s.origin === "llm" ? "Proposed by AI" : "Standard scenario"}
        </Chip>
        {s.decision_area && <Chip>{humanize(s.decision_area)}</Chip>}
        {s.linked_requirements.map((rid) => (
          <button
            key={rid}
            type="button"
            className="font-mono underline underline-offset-2"
            onClick={() => onSelectItem(rid)}
          >
            {rid}
          </button>
        ))}
      </div>
      <h3 id={`${s.id}-title`} className="font-semibold">
        {s.title}
      </h3>
      <p className="text-sm">
        <span className="font-medium">Situation:</span> {s.situation}
      </p>

      {chosen ? (
        <div className="rounded-md bg-emerald-50 p-3 text-sm ring-1 ring-emerald-300">
          <p className="font-medium">✓ Client chose: {chosen.label}</p>
          <p className="mt-1">Business rule: {chosen.rule}</p>
          <p className="mt-1 text-xs text-slate-600">
            Added to the Semantic Lock and the brief. Undo it from History to choose again.
          </p>
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const r = s.responses.find((x) => x.id === pick);
            if (r) {
              void run(`${s.id}: client chose “${r.label}”`, (id) =>
                api.chooseResponse(id, s.id, r.id),
              );
            }
          }}
          className="space-y-2"
        >
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">What should happen?</legend>
            {s.responses.map((r) => (
              <label key={r.id} className="flex gap-2 text-sm">
                <input
                  type="radio"
                  name={`${s.id}-response`}
                  value={r.id}
                  checked={pick === r.id}
                  onChange={() => setPick(r.id)}
                  className="mt-1"
                />
                <span>
                  <span className="font-medium">{r.label}</span>
                  <span className="block text-xs text-slate-600">Rule: {r.rule}</span>
                </span>
              </label>
            ))}
          </fieldset>
          <Button type="submit" size="sm" variant="primary" disabled={busy || !pick}>
            Record the client’s choice
          </Button>
        </form>
      )}
    </article>
  );
}

export function ScenarioList({ onSelectItem }: { onSelectItem: (id: string) => void }) {
  const { session, run, busy, scenariosLoading } = useSession();
  if (!session) return null;

  if (session.scenarios.length === 0 && scenariosLoading) {
    return (
      <p
        role="status"
        className="animate-pulse rounded-lg bg-white p-4 text-sm shadow-sm ring-1 ring-slate-200"
      >
        Preparing real-life situations for this request…
      </p>
    );
  }

  if (session.scenarios.length === 0 && "scenarios" in session.prompt_versions) {
    return (
      <p className="rounded-lg bg-white p-4 text-sm shadow-sm ring-1 ring-slate-200">
        No standard scenario fits this request, and the AI proposed none. Use the questions instead.
      </p>
    );
  }
  if (session.scenarios.length === 0) {
    return (
      <div className="space-y-3 rounded-lg bg-white p-4 text-sm shadow-sm ring-1 ring-slate-200">
        <p>
          The situation cards could not be prepared automatically. They ask the client about
          concrete situations, such as two customers ordering the last cake, instead of abstract
          rules. One AI call rewords a standard set for this client.
        </p>
        <Button
          variant="primary"
          disabled={busy}
          aria-busy={busy}
          onClick={() => run("Scenario cards added", (id) => api.offerScenarios(id))}
        >
          {busy ? "Asking the AI…" : "Try again: suggest scenarios"}
        </Button>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">
        Read each situation to the client and record what they choose. Their choice becomes a
        business rule in the brief and adds one follow-up question.
      </p>
      {session.scenarios.map((s) => (
        <ScenarioCard key={s.id} scenario={s} onSelectItem={onSelectItem} />
      ))}
    </div>
  );
}
