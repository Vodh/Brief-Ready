// One question as a form: big, easy choices, a plain "why this matters", and a beginner-friendly
// suggested answer. "Use this" saves the suggestion as the user's own answer in one click; until then
// it is only a suggestion. Every question also takes a custom answer and
// "Not sure yet" ("Not decided yet").
//
// Each answer can carry a one-line trade-off ("Simplest, but no online sales"), and a suggestion
// can show the request's own words it rests on. A typed answer can be previewed ("What would
// this change?") before it is saved.

import { AnimatePresence, motion } from "motion/react";
import { useId, useState } from "react";
import type { FormEvent } from "react";

import { quick } from "../lib/motion";
import { suggestionAnswer } from "../lib/questions";
import type { AnswerBody, Question, WhatIfOutcome } from "../types";
import { Button } from "./ui";
import { OutcomeCard } from "./WhatIfPanel";

interface Props {
  question: Question;
  busy: boolean;
  onAnswer: (body: AnswerBody) => void;
  /** Hide the suggestion box (e.g. when changing an answer that was already given). */
  hideSuggestion?: boolean;
  /** Preview what a typed answer would change (no answer is recorded). */
  onPreview?: (body: AnswerBody) => Promise<WhatIfOutcome | null>;
}

const OTHER = "__other__";

function initialChoice(q: Question): string {
  const a = q.answer;
  if (!a || a.not_decided || a.value === null) return "";
  if (a.custom) return OTHER;
  if (typeof a.value === "boolean") return a.value ? "yes" : "no";
  return String(a.value);
}

const field =
  "w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-[15px] shadow-sm focus:border-violet-500 focus:outline-2 focus:outline-violet-200";

export function QuestionField({
  question: q,
  busy,
  onAnswer,
  hideSuggestion = false,
  onPreview,
}: Props) {
  const id = useId();
  const [choice, setChoice] = useState(initialChoice(q));
  const [custom, setCustom] = useState(q.answer?.custom ? String(q.answer.value ?? "") : "");
  const [preview, setPreview] = useState<WhatIfOutcome | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const usesChoices = q.type === "multiple_choice" || q.type === "yes_no";
  const choices =
    q.type === "yes_no"
      ? [
          { value: "yes", label: "Yes" },
          { value: "no", label: "No" },
        ]
      : q.options.map((o) => ({ value: o, label: o }));
  const suggestion = hideSuggestion ? null : suggestionAnswer(q);
  const suggestionNote = q.suggested_answer ? q.option_notes[q.suggested_answer] : undefined;

  const body = (): AnswerBody | null => {
    if (choice === OTHER || (!usesChoices && q.type === "text")) {
      const text = (choice === OTHER ? custom : choice).trim();
      return text ? { value: text, custom: choice === OTHER } : null;
    }
    if (!choice) return null;
    if (q.type === "yes_no") return { value: choice === "yes" };
    if (q.type === "number") {
      const n = Number(choice);
      return Number.isFinite(n) ? { value: n } : null;
    }
    return { value: choice };
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const b = body();
    if (b) onAnswer(b);
  };
  const ready = body() !== null;
  const typed = choice === OTHER || !usesChoices;
  const runPreview = async () => {
    const b = body();
    if (!b || !onPreview) return;
    setPreviewing(true);
    try {
      setPreview(await onPreview(b));
    } finally {
      setPreviewing(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4" aria-labelledby={`${id}-q`}>
      <div className="space-y-1.5">
        <p id={`${id}-q`} className="text-lg leading-snug font-bold text-slate-900">
          {q.text}
        </p>
        {q.explanation && (
          <p className="text-sm text-slate-600">
            <span className="font-semibold text-slate-700">Why this matters: </span>
            {q.explanation}
          </p>
        )}
      </div>

      {suggestion && q.suggested_answer && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-violet-50 px-4 py-3 ring-1 ring-violet-200">
          <p className="text-sm text-violet-950">
            <span aria-hidden="true">💡 </span>
            <span className="font-semibold">Suggested for beginners:</span>{" "}
            <span className="font-bold">{q.suggested_answer}</span>
            {q.suggestion_basis && (
              <span className="mt-0.5 block text-xs text-violet-900">
                Based on your request: <q className="font-semibold">{q.suggestion_basis}</q>
              </span>
            )}
            {suggestionNote && (
              <span className="mt-0.5 block text-xs text-violet-900">
                Trade-off: {suggestionNote}
              </span>
            )}
            <span className="block text-xs text-violet-800">
              A suggestion, not a decision. It only counts once you choose it.
            </span>
          </p>
          <Button
            size="sm"
            variant="primary"
            disabled={busy}
            onClick={() => onAnswer(suggestion)}
            aria-label={`Use this suggestion: ${q.suggested_answer}`}
          >
            Use this
          </Button>
        </div>
      )}

      {usesChoices ? (
        <fieldset className="space-y-2">
          <legend className="sr-only">{q.text}</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {[...choices, { value: OTHER, label: "Something else…" }].map((c) => {
              const note = c.value === OTHER ? undefined : q.option_notes[c.label];
              return (
                <motion.label
                  key={c.value}
                  whileTap={{ scale: 0.98 }}
                  className="flex cursor-pointer items-start gap-3 rounded-xl border-2 border-slate-200 bg-white px-4 py-3 text-[15px] font-medium transition-colors hover:border-violet-300 has-checked:border-violet-600 has-checked:bg-violet-50 has-focus-visible:outline-2 has-focus-visible:outline-violet-600"
                >
                  <input
                    type="radio"
                    name={`${id}-choice`}
                    value={c.value}
                    checked={choice === c.value}
                    onChange={() => {
                      setChoice(c.value);
                      setPreview(null);
                    }}
                    className="mt-1 size-4 shrink-0 accent-violet-700"
                  />
                  <span>
                    {c.label}
                    {note && " "}
                    {note && (
                      <span className="mt-0.5 block text-xs font-normal text-slate-600">
                        {note}
                      </span>
                    )}
                  </span>
                </motion.label>
              );
            })}
          </div>
          {choice === OTHER && (
            <label className="block text-sm">
              <span className="sr-only">Your own answer</span>
              <input
                className={field}
                value={custom}
                onChange={(e) => {
                  setCustom(e.target.value);
                  setPreview(null);
                }}
                placeholder="Type your answer"
                spellCheck
                autoCapitalize="sentences"
                autoFocus
              />
            </label>
          )}
        </fieldset>
      ) : (
        <label className="block text-sm">
          <span className="sr-only">Answer</span>
          {q.type === "text" ? (
            <textarea
              className={field}
              rows={2}
              value={choice}
              onChange={(e) => {
                setChoice(e.target.value);
                setPreview(null);
              }}
              placeholder="Type your answer"
              spellCheck
              autoCapitalize="sentences"
            />
          ) : (
            <input
              type={q.type === "number" ? "number" : "date"}
              className={`${field} max-w-xs`}
              value={choice}
              onChange={(e) => setChoice(e.target.value)}
            />
          )}
        </label>
      )}

      <AnimatePresence initial={false}>
        {preview && (
          <motion.ul
            key="preview"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, transition: quick }}
            aria-live="polite"
          >
            <OutcomeCard o={preview} busy={busy} />
          </motion.ul>
        )}
      </AnimatePresence>

      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="dark" disabled={busy || !ready}>
          Save answer
        </Button>
        <Button disabled={busy} onClick={() => onAnswer({ not_decided: true })}>
          Not sure yet
        </Button>
        {onPreview && typed && (
          <Button
            variant="ghost"
            disabled={busy || !ready || previewing}
            aria-busy={previewing}
            onClick={() => void runPreview()}
          >
            🔮 What would this change?
          </Button>
        )}
      </div>
    </form>
  );
}
