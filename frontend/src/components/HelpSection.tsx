// "Help & guide" at the bottom of every page: how BriefReady works, what the labels mean, and
// what each button does. Collapsed by default; the header's Help button opens it.

import type { ReactNode } from "react";

export const HELP_ID = "help";

/** Open the help section and scroll to it. */
export function openHelp() {
  const el = document.getElementById(HELP_ID);
  if (el instanceof HTMLDetailsElement) {
    el.open = true;
    el.scrollIntoView({ block: "start" });
    el.querySelector("summary")?.focus();
  }
}

const BUTTONS: { name: string; what: ReactNode }[] = [
  {
    name: "Try the example",
    what: "Fills in a sample request so you can see how BriefReady works.",
  },
  {
    name: "Analyse request",
    what: "Sends your request to the AI. Code then checks every quote against your exact words.",
  },
  {
    name: "Use this",
    what: "Saves the suggested answer as your answer in one click. Until you press it, a suggestion is never treated as a decision.",
  },
  { name: "Save answer", what: "Saves the choice you picked or the answer you typed." },
  {
    name: "One at a time / All questions",
    what: "One at a time walks you through each question and situation in order. All questions shows the full list at once.",
  },
  {
    name: "🔮 Compare answers",
    what: "Before you pick, shows what each answer would change: which items it settles, which questions it makes unnecessary, what it adds to the build, and its trade-off. Nothing is saved until you choose.",
  },
  {
    name: "🔮 What would this change?",
    what: "Previews a typed answer the same way, before you save it.",
  },
  {
    name: "Easier follow-up",
    what: "If a typed answer is too vague to build from (like “soon” or “not sure”), you get a simpler question next: a few choices, then two, then one yes/no. At most three.",
  },
  {
    name: "← Previous",
    what: "Goes back to the last question you answered, so you can change it.",
  },
  {
    name: "Something else…",
    what: "Lets you type your own answer when none of the choices fit.",
  },
  {
    name: "Not sure yet",
    what: "Keeps the question open. It appears in the brief as “To be confirmed”, with the suggestion next to it.",
  },
  {
    name: "Change",
    what: "Changes an answer you already gave. Items that depend on it are flagged for a re-check.",
  },
  {
    name: "Select a requirement",
    what: "Click a row in Requirements, or a highlight in your request, to see its exact quote and its actions.",
  },
  { name: "More ▾", what: "Less common actions, so the main screen stays simple." },
  {
    name: "Remove this question",
    what: "Hides a question you don't need. It can be undone in History.",
  },
  {
    name: "Add your own question",
    what: "Adds a question that BriefReady did not think of.",
  },
  {
    name: "Approve / Approve all",
    what: "Confirms that an item from the request should be built. Approved items go into “Must implement” in the brief.",
  },
  {
    name: "Edit",
    what: "Fixes an item's wording, its quote or its category. A new quote must appear in your request.",
  },
  {
    name: "Possible meanings",
    what: "Shows 2–3 ways an unclear phrase could be read, so you can pick the one the client meant.",
  },
  { name: "Decide later", what: "Parks an item. It stays in “Must not decide without approval”." },
  {
    name: "Not needed",
    what: "Marks an item as not wanted. It moves to “Must not implement”.",
  },
  {
    name: "🎬 Picture this",
    what: "Short real-life situations (like two customers ordering the last cake), shown between questions. The client's choice becomes a business rule. Skip for now brings it back at the end.",
  },
  {
    name: "Undo",
    what: "Reverses your last action. History lists every action and lets you undo it.",
  },
  {
    name: "Build brief",
    what: "Opens your brief: the confirmed requirements, the checklist, the plan and the Semantic Lock. You can edit it, copy it, or download it as Markdown or PDF.",
  },
  {
    name: "Copy brief / Copy Markdown",
    what: "Copies the brief so you can paste it into an email, a document or a tool like Notion.",
  },
  { name: "Download .md", what: "Saves the brief as a Markdown file." },
  {
    name: "Download PDF",
    what: "Saves the brief, with your edits, as a PDF file. Rupee amounts show as “Rs.” in the PDF.",
  },
  { name: "Start over", what: "Clears this session so you can paste a new request." },
];

export function HelpSection() {
  return (
    <details
      id={HELP_ID}
      className="group scroll-mt-20 rounded-3xl bg-white text-slate-900 shadow-sm ring-1 ring-slate-200"
    >
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-3xl p-5 text-lg font-extrabold focus-visible:outline-2 focus-visible:outline-violet-600 sm:p-6 [&::-webkit-details-marker]:hidden">
        <span>
          <span aria-hidden="true">❓ </span>Help & guide: how to use BriefReady
        </span>
        <span
          aria-hidden="true"
          className="text-slate-500 transition-transform group-open:rotate-180"
        >
          ▾
        </span>
      </summary>
      <div className="grid gap-8 border-t border-slate-200 p-5 text-sm leading-6 text-slate-700 sm:p-6 lg:grid-cols-2">
        <section aria-labelledby="help-steps" className="space-y-3">
          <h3 id="help-steps" className="text-base font-bold text-slate-900">
            How it works in 3 steps
          </h3>
          <ol className="list-decimal space-y-2 pl-5">
            <li>
              <strong>Paste</strong> one client request (an email or message) and press{" "}
              <em>Analyse request</em>.
            </li>
            <li>
              <strong>Answer</strong> the questions, one at a time. Each one says why it matters,
              offers a suggested answer and shows each choice's trade-off. Not sure? Press{" "}
              <em>Compare answers</em> to see what each one changes, or skip with{" "}
              <em>Not sure yet</em>.
            </li>
            <li>
              Press <strong>Build brief</strong> to get your brief, then copy it or download it as
              Markdown or PDF.
            </li>
          </ol>

          <h3 className="pt-2 text-base font-bold text-slate-900">What the labels mean</h3>
          <dl className="space-y-2">
            <div>
              <dt className="font-semibold text-emerald-800">✓ Confirmed</dt>
              <dd>
                The request clearly says this. The exact words are highlighted in your request.
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-amber-800">? Unclear</dt>
              <dd>
                The request mentions it, but too vaguely to build (for example “modern” or “soon”).
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-rose-800">○ Missing</dt>
              <dd>Every project needs this, but the request does not mention it.</dd>
            </div>
          </dl>

          <h3 className="pt-2 text-base font-bold text-slate-900">Good to know</h3>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              <strong>Suggestions are never filled in for you.</strong> An answer only counts when
              you choose it. Open questions show in the brief as “To be confirmed”, with the
              suggestion beside them, so nothing is assumed by mistake.
            </li>
            <li>
              <strong>Confirmed is not the same as approved.</strong> Confirmed means the request
              says it. <em>Not signed off yet</em> means you haven’t approved it. Only approved
              items go into “Must implement”.
            </li>
            <li>
              <strong>Conflicts are never settled for you.</strong> If an answer says the opposite
              of the request (for example “classic” when the request says “modern”), both are kept
              and the item waits until you choose, or press <em>Both can stand</em>.
            </li>
            <li>
              <strong>“Most important”</strong> marks the five questions that change the most: how
              much the answer changes the project, how risky a wrong guess is, how many other
              decisions depend on it, and how easy it is to answer.
            </li>
            <li>
              <strong>Saved responses:</strong> when the AI is busy, the example request uses
              answers recorded earlier. The page says so when that happens.
            </li>
          </ul>
        </section>

        <section aria-labelledby="help-buttons" className="space-y-3">
          <h3 id="help-buttons" className="text-base font-bold text-slate-900">
            What each button does
          </h3>
          <dl className="divide-y divide-slate-100 rounded-2xl ring-1 ring-slate-200">
            {BUTTONS.map((b) => (
              <div key={b.name} className="grid gap-1 px-4 py-2.5 sm:grid-cols-[11rem_1fr]">
                <dt className="font-semibold text-slate-900">{b.name}</dt>
                <dd>{b.what}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
    </details>
  );
}
