// The questions, grouped by what kind of gap they settle: Missing, Unclear, then Confirmed.
// Inside each group the most important come first (ranked on the server:
// P = max(1, D) × impact × risk ÷ effort). The top five are marked "Most important".

import { useState } from "react";
import type { FormEvent } from "react";

import { api } from "../api/client";
import { humanize, QUESTION_STATE_LABEL } from "../lib/labels";
import { GROUP_COPY, groupQuestions } from "../lib/questions";
import { answerText } from "../lib/review";
import { useSession } from "../state/SessionContext";
import { QUESTION_TYPES } from "../types";
import type { AnswerBody, Question, QuestionType, RequirementRecord, Status } from "../types";
import { QuestionField } from "./QuestionField";
import { Button, Card, Chip, MoreMenu } from "./ui";

const GROUP_STYLE: Record<Status, { bar: string; pill: string; icon: string }> = {
  missing: { bar: "bg-rose-600", pill: "bg-rose-100 text-rose-900", icon: "○" },
  unclear: { bar: "bg-amber-500", pill: "bg-amber-100 text-amber-900", icon: "?" },
  confirmed: { bar: "bg-emerald-600", pill: "bg-emerald-100 text-emerald-900", icon: "✓" },
};

function useQuestionActions() {
  const { run } = useSession();
  return {
    answer: (q: Question, body: AnswerBody) =>
      run(body.not_decided ? `Marked “not sure yet”` : `Answer saved`, (id) =>
        api.answer(id, q.id, body),
      ),
    remove: (q: Question) =>
      run(`Question removed`, (id) => api.questionOp(id, { op: "remove", question_id: q.id })),
  };
}

function QuestionCard({
  q,
  status,
  top,
  onSelectItem,
}: {
  q: Question;
  status: Status;
  top: boolean;
  onSelectItem: (id: string) => void;
}) {
  const { busy } = useSession();
  const actions = useQuestionActions();
  const style = GROUP_STYLE[status];
  return (
    <li>
      <Card className="relative overflow-hidden p-5 pl-6">
        <span aria-hidden="true" className={`absolute inset-y-0 left-0 w-1.5 ${style.bar}`} />
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            {top && <Chip tone="violet">★ Most important</Chip>}
            {q.state === "deferred" && <Chip tone="amber">Not sure yet</Chip>}
            {q.parent_question_id && <Chip tone="sky">Follow-up</Chip>}
            {q.decision_area && <Chip>{humanize(q.decision_area)}</Chip>}
            {q.linked_requirements.map((rid) => (
              <button
                key={rid}
                type="button"
                className="rounded font-mono text-xs text-slate-500 underline-offset-2 hover:text-slate-800 hover:underline"
                onClick={() => onSelectItem(rid)}
                aria-label={`Show item ${rid}`}
              >
                {rid}
              </button>
            ))}
          </div>
          <MoreMenu
            label={`More actions for question ${q.id}`}
            disabled={busy}
            items={[
              { label: "Remove this question", danger: true, onSelect: () => actions.remove(q) },
            ]}
          />
        </div>
        <QuestionField
          key={`${q.id}-${q.state}`}
          question={q}
          busy={busy}
          onAnswer={(b) => actions.answer(q, b)}
        />
      </Card>
    </li>
  );
}

export function QuestionQueue({ onSelectItem }: { onSelectItem: (id: string) => void }) {
  const { session, queue } = useSession();
  if (!session) return null;
  const { groups, answered, skipped, openCount } = groupQuestions(
    session.questions,
    session.requirements,
  );
  const stillOpen = session.requirements.filter(
    (r) => r.status !== "confirmed" && r.review_state !== "rejected",
  ).length;
  const topIds = new Set(queue.map((q) => q.id));

  return (
    <div className="space-y-8">
      {openCount === 0 ? (
        <Card className="p-6 text-center">
          <p className="text-lg font-bold">🎉 All questions are answered.</p>
          {stillOpen > 0 && (
            <p className="mt-1 text-sm font-medium text-amber-900">
              {stillOpen} {stillOpen === 1 ? "item is" : "items are"} still unclear or missing. The
              brief lists {stillOpen === 1 ? "it" : "them"} as “To be confirmed”. Add a question
              below, or open <strong>Review all items</strong> to settle{" "}
              {stillOpen === 1 ? "it" : "them"}.
            </p>
          )}
          <p className="mt-1 text-sm text-slate-600">
            Press <strong>Submit & get my brief</strong> below to see your brief.
          </p>
        </Card>
      ) : (
        groups.map((g) => (
          <section key={g.status} aria-labelledby={`group-${g.status}`} className="space-y-3">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <h3
                id={`group-${g.status}`}
                className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-extrabold tracking-wide uppercase ${GROUP_STYLE[g.status].pill}`}
              >
                <span aria-hidden="true">{GROUP_STYLE[g.status].icon}</span>
                {GROUP_COPY[g.status].title}
                <span className="font-bold opacity-80">({g.questions.length})</span>
              </h3>
              <p className="text-sm text-slate-600">{GROUP_COPY[g.status].description}</p>
            </div>
            <ol className="space-y-4">
              {g.questions.map((q) => (
                <QuestionCard
                  key={q.id}
                  q={q}
                  status={g.status}
                  top={topIds.has(q.id)}
                  onSelectItem={onSelectItem}
                />
              ))}
            </ol>
          </section>
        ))
      )}

      {answered.length > 0 && (
        <section aria-labelledby="answered-title" className="space-y-3">
          <h3 id="answered-title" className="text-lg font-bold">
            ✓ Your answers ({answered.length})
          </h3>
          <Card>
            <ul className="divide-y divide-slate-200">
              {answered.map((q) => (
                <AnsweredQuestion key={q.id} q={q} />
              ))}
            </ul>
          </Card>
        </section>
      )}

      {skipped.length > 0 && (
        <details className="text-sm text-slate-600">
          <summary className="cursor-pointer font-medium">
            Not needed any more ({skipped.length})
          </summary>
          <ul className="mt-2 space-y-1 pl-4">
            {skipped.map((q) => (
              <li key={q.id}>
                <span className={q.state === "removed" ? "line-through" : ""}>{q.text}</span>{" "}
                <Chip>{QUESTION_STATE_LABEL[q.state]}</Chip>
                {q.hidden_reason && <span className="block text-xs">{q.hidden_reason}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}

      <AddQuestion requirements={session.requirements} />
    </div>
  );
}

function AnsweredQuestion({ q }: { q: Question }) {
  const { busy } = useSession();
  const actions = useQuestionActions();
  const [changing, setChanging] = useState(false);
  return (
    <li className="p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium text-slate-900">{q.text}</p>
          <p className="mt-0.5 text-sm text-emerald-800">
            <span aria-hidden="true">✓ </span>
            <strong>{answerText(q)}</strong>
          </p>
        </div>
        <Button size="sm" onClick={() => setChanging(!changing)} aria-expanded={changing}>
          {changing ? "Cancel" : "Change"}
        </Button>
      </div>
      {changing && (
        <div className="mt-3 rounded-xl bg-slate-50 p-4">
          <p className="mb-3 text-xs text-slate-600">
            Changing an answer marks the items that depend on it for a re-check. Nothing is deleted.
          </p>
          <QuestionField
            question={q}
            busy={busy}
            hideSuggestion
            onAnswer={async (b) => {
              if (await actions.answer(q, b)) setChanging(false);
            }}
          />
        </div>
      )}
    </li>
  );
}

function AddQuestion({ requirements }: { requirements: RequirementRecord[] }) {
  const { run, busy } = useSession();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [type, setType] = useState<QuestionType>("text");
  const [options, setOptions] = useState("");
  const [link, setLink] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const opts = options
      .split("\n")
      .map((o) => o.trim())
      .filter(Boolean);
    const linked = requirements.find((r) => r.id === link);
    const ok = await run("Question added", (id) =>
      api.questionOp(id, {
        op: "add",
        question: {
          text: text.trim(),
          type,
          options: type === "multiple_choice" ? opts : [],
          linked_requirements: linked ? [linked.id] : [],
          decision_area: linked ? null : "functions_and_content",
        },
      }),
    );
    if (ok) {
      setText("");
      setOptions("");
      setLink("");
      setOpen(false);
    }
  };

  const field = "mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm";
  if (!open) {
    return (
      <Button variant="ghost" onClick={() => setOpen(true)} aria-expanded={false}>
        + Add your own question
      </Button>
    );
  }
  return (
    <Card className="p-5">
      <form onSubmit={submit} className="space-y-3" aria-label="Add a question">
        <label className="block text-sm font-semibold">
          Question
          <input
            className={field}
            value={text}
            onChange={(e) => setText(e.target.value)}
            required
          />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-sm font-semibold">
            Answer type
            <select
              className={field}
              value={type}
              onChange={(e) => setType(e.target.value as QuestionType)}
            >
              {QUESTION_TYPES.map((t) => (
                <option key={t} value={t}>
                  {humanize(t)}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-semibold">
            About an item (optional)
            <select className={field} value={link} onChange={(e) => setLink(e.target.value)}>
              <option value="">None</option>
              {requirements.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id}: {r.text.slice(0, 60)}
                </option>
              ))}
            </select>
          </label>
        </div>
        {type === "multiple_choice" && (
          <label className="block text-sm font-semibold">
            Choices (one per line, at least two)
            <textarea
              className={field}
              rows={3}
              value={options}
              onChange={(e) => setOptions(e.target.value)}
            />
          </label>
        )}
        <div className="flex gap-2">
          <Button type="submit" variant="dark" disabled={busy || !text.trim()}>
            Add question
          </Button>
          <Button onClick={() => setOpen(false)}>Cancel</Button>
        </div>
      </form>
    </Card>
  );
}
