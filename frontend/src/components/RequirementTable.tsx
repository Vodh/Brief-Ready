// Every item from the request with its label and evidence (approved design, "Requirements").
// The server decides what each action does; the UI only explains the rules up front.

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import { api } from "../api/client";
import { flagLabel, humanize, SOURCE_LABEL } from "../lib/labels";
import { GROUP_COPY } from "../lib/questions";
import { approveBlocker, canInterpret, evidenceText, signOff } from "../lib/review";
import { useSession } from "../state/SessionContext";
import { CATEGORIES } from "../types";
import type {
  Category,
  Interpretation,
  RequirementChanges,
  RequirementRecord,
  Status,
} from "../types";
import { InterpretationCards } from "./InterpretationCards";
import { Button, Chip, MoreMenu, StatusBadge } from "./ui";

const ALERT_FLAGS = new Set(["conflict", "impact_review", "injection_suspect"]);
const ORDER: Status[] = ["confirmed", "unclear", "missing"];
const prefersMotion = () => !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

type Filter = "all" | Status;

interface Props {
  requirements: RequirementRecord[];
  interpretations?: Interpretation[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

/** The design's requirements list: filter tabs, compact rows, and the selected row opens its
 * evidence and actions. One main action (Approve); the rest are one click away. */
export function RequirementTable({
  requirements,
  interpretations = [],
  selectedId,
  onSelect,
}: Props) {
  const { approveMany, busy } = useSession();
  const [filter, setFilter] = useState<Filter>("all");
  const [panel, setPanel] = useState<"edit" | "meanings" | null>(null);
  const count = (s: Status) => requirements.filter((r) => r.status === s).length;
  const shown = requirements
    .filter((r) => filter === "all" || r.status === filter)
    .sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));
  const approvable = requirements.filter(
    (r) => r.status === "confirmed" && approveBlocker(r) === null && r.review_state !== "rejected",
  );
  const tabs: [Filter, string][] = [
    ["all", `All ${requirements.length}`],
    ...ORDER.map((s): [Filter, string] => [s, `${GROUP_COPY[s].title} ${count(s)}`]),
  ];

  // A newly selected item (from a highlight or a question) shows even if it was filtered out,
  // and any open edit or meanings panel closes (adjusted during render, not in an effect).
  const [lastSelected, setLastSelected] = useState(selectedId);
  if (selectedId !== lastSelected) {
    setLastSelected(selectedId);
    setPanel(null);
    const r = requirements.find((x) => x.id === selectedId);
    if (r && filter !== "all" && r.status !== filter) setFilter("all");
  }

  return (
    <div className="flex flex-col gap-3.5">
      <div
        role="group"
        aria-label="Filter by status"
        className="flex flex-wrap gap-1 self-start rounded-[18px] bg-slate-100 p-1"
      >
        {tabs.map(([key, label]) => {
          const on = filter === key;
          return (
            <button
              key={key}
              type="button"
              aria-pressed={on}
              onClick={() => setFilter(key)}
              className={`br-btn min-h-9 rounded-full px-2.5 py-1.5 text-xs font-semibold ${on ? "bg-white text-slate-900 shadow-[0_2px_8px_rgba(29,53,87,0.12)]" : "text-brand-link hover:text-slate-900"}`}
            >
              {label}
            </button>
          );
        })}
      </div>
      {approvable.length > 0 && filter !== "unclear" && filter !== "missing" && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-950 ring-1 ring-emerald-200">
          <span>
            {approvable.length} confirmed {approvable.length === 1 ? "item is" : "items are"} not
            signed off yet.
          </span>
          <Button
            size="sm"
            variant="success"
            disabled={busy}
            onClick={() => approveMany(approvable.map((r) => r.id))}
          >
            ✓ Approve all {approvable.length}
          </Button>
        </div>
      )}
      <ul className="m-0 flex list-none flex-col gap-1.5 p-0" aria-label="Requirements">
        {shown.map((r) => (
          <Item
            key={r.id}
            r={r}
            selected={r.id === selectedId}
            panel={r.id === selectedId ? panel : null}
            interpretation={interpretations.find((i) => i.requirement_id === r.id)}
            onSelect={() => onSelect(r.id)}
            onPanel={(p) => setPanel(panel === p ? null : p)}
            onClosePanel={() => setPanel(null)}
          />
        ))}
        {shown.length === 0 && (
          <li className="rounded-2xl bg-slate-50 p-4 text-sm text-slate-600">
            Nothing with this label.
          </li>
        )}
      </ul>
    </div>
  );
}

function Item({
  r,
  selected,
  panel,
  interpretation,
  onSelect,
  onPanel,
  onClosePanel,
}: {
  r: RequirementRecord;
  selected: boolean;
  panel: "edit" | "meanings" | null;
  interpretation: Interpretation | undefined;
  onSelect: () => void;
  onPanel: (panel: "edit" | "meanings") => void;
  onClosePanel: () => void;
}) {
  const { run, busy } = useSession();
  const ref = useRef<HTMLLIElement>(null);
  const blocker = approveBlocker(r);
  const rejected = r.review_state === "rejected";
  const sign = signOff(r);
  const approved = r.review_state === "approved" && !sign.conflict;
  const showReview = r.review_state !== "pending" || r.status === "confirmed";

  useEffect(() => {
    if (selected)
      ref.current?.scrollIntoView?.({
        block: "nearest",
        behavior: prefersMotion() ? "smooth" : "auto",
      });
  }, [selected]);

  const act = (action: "approve" | "reject" | "defer", label: string) =>
    run(`${r.id} ${label}`, (id) => api.decide(id, { action, target_id: r.id }));

  return (
    <li
      ref={ref}
      aria-current={selected ? "true" : undefined}
      className={`rounded-[14px] border transition-colors duration-500 ${selected ? "border-brand-cerulean bg-[#E3F2F3]" : "border-[#E3EFEF] bg-white"} ${rejected ? "text-slate-500" : ""}`}
    >
      <button
        type="button"
        onClick={onSelect}
        aria-expanded={selected}
        className="br-row flex w-full flex-col gap-1 rounded-[13px] px-3.5 py-2.5 text-left"
      >
        <span className="flex items-center justify-between gap-2">
          <span className="font-mono text-xs text-slate-600">
            <span className="sr-only">Select</span> {r.id}
          </span>
          <StatusBadge status={r.status} />
        </span>
        <span
          className={`text-[15px] leading-snug font-semibold ${rejected ? "line-through" : ""}`}
        >
          {r.text}
        </span>
        <span className="truncate text-[13px] text-slate-600">
          {r.open_detail ?? evidenceText(r)}
          {showReview && ` · ${sign.label}`}
        </span>
      </button>

      {selected && (
        <div className="br-in flex flex-col gap-3 rounded-b-[13px] border-t border-[#D3E8E9] bg-white/70 px-3.5 py-3">
          <p className="text-sm">
            <span className={r.quote ? "text-slate-800 italic" : "text-slate-600"}>
              {evidenceText(r)}
            </span>
            <span className="text-xs text-slate-600"> · {SOURCE_LABEL[r.source_type]}</span>
          </p>
          <div className="flex flex-wrap gap-1">
            <Chip>{humanize(r.decision_area)}</Chip>
            {showReview && (
              <Chip
                tone={
                  approved
                    ? "emerald"
                    : rejected || sign.conflict
                      ? "rose"
                      : r.review_state === "pending"
                        ? "slate"
                        : "amber"
                }
              >
                {approved ? "✓ " : ""}
                {sign.label}
              </Chip>
            )}
            {r.flags.map((f) => (
              <Chip key={f} tone={ALERT_FLAGS.has(f) ? "rose" : "amber"}>
                {flagLabel(f)}
              </Chip>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {!approved && !blocker && (
              <Button
                size="sm"
                variant="success"
                disabled={busy}
                onClick={() => act("approve", "approved")}
              >
                Approve
              </Button>
            )}
            {r.review_state !== "deferred" && (
              <Button size="sm" disabled={busy} onClick={() => act("defer", "set to decide later")}>
                Decide later
              </Button>
            )}
            {!rejected && (
              <Button
                size="sm"
                variant="danger"
                disabled={busy}
                onClick={() => act("reject", "rejected")}
              >
                Not needed
              </Button>
            )}
            <MoreMenu
              label={`More actions for ${r.id}`}
              disabled={busy}
              items={[
                { label: "Edit", onSelect: () => onPanel("edit") },
                {
                  label: interpretation?.chosen_option_id
                    ? "Possible meanings ✓"
                    : "Possible meanings",
                  onSelect: () => onPanel("meanings"),
                  hidden: !(interpretation || canInterpret(r)),
                },
              ]}
            />
          </div>
          {blocker && !approved && <p className="text-xs text-slate-600">{blocker}</p>}
          {panel === "edit" && (
            <div className="rounded-xl bg-slate-50 p-4">
              <EditForm r={r} onDone={onClosePanel} />
            </div>
          )}
          {panel === "meanings" && (
            <div className="rounded-xl bg-slate-50 p-4">
              <InterpretationCards r={r} interpretation={interpretation} />
            </div>
          )}
        </div>
      )}
    </li>
  );
}

function EditForm({ r, onDone }: { r: RequirementRecord; onDone: () => void }) {
  const { run, busy } = useSession();
  const [text, setText] = useState(r.text);
  const [quote, setQuote] = useState(r.quote ?? "");
  const [category, setCategory] = useState<Category>(r.category);
  const [detail, setDetail] = useState(r.open_detail ?? "");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const changes: RequirementChanges = {};
    if (text.trim() !== r.text) changes.text = text.trim();
    if (quote.trim() !== (r.quote ?? "")) changes.quote = quote.trim();
    if (category !== r.category) changes.category = category;
    if (detail.trim() !== (r.open_detail ?? "")) changes.open_detail = detail.trim();
    if (Object.keys(changes).length === 0) return onDone();
    const ok = await run(`${r.id} edited`, (id) =>
      api.decide(id, { action: "edit", target_id: r.id, changes }),
    );
    if (ok) onDone();
  };

  const field = "mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm";
  return (
    <form onSubmit={submit} className="grid gap-3 md:grid-cols-2" aria-label={`Edit ${r.id}`}>
      <label className="text-sm font-semibold md:col-span-2">
        Requirement text
        <textarea
          className={field}
          rows={2}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      <label className="text-sm font-semibold">
        Quote from the request
        <input className={field} value={quote} onChange={(e) => setQuote(e.target.value)} />
        <span className="mt-1 block text-xs font-normal text-slate-500">
          Must appear in the original request. Code checks it. Leave empty to remove it.
        </span>
      </label>
      <label className="text-sm font-semibold">
        Category
        <select
          className={field}
          value={category}
          onChange={(e) => setCategory(e.target.value as Category)}
        >
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {humanize(c)}
            </option>
          ))}
        </select>
      </label>
      <label className="text-sm font-semibold md:col-span-2">
        What is still open (optional)
        <input className={field} value={detail} onChange={(e) => setDetail(e.target.value)} />
      </label>
      <div className="flex gap-2 md:col-span-2">
        <Button type="submit" variant="dark" disabled={busy}>
          Save edit
        </Button>
        <Button onClick={onDone}>Cancel</Button>
      </div>
    </form>
  );
}
