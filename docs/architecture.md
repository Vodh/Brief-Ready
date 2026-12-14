# Architecture

> Status: all 11 components are built and used by the frontend. Production runs as one Docker container on Render's free plan (`render.yaml`). Keep this file in sync with the code.

## Flow (E11 orchestrator state machine)

```
INPUT → EXTRACT → VALIDATE → REGISTER → CLARIFY → HUMAN_REVIEW ─┐
                     ▲                                          │
                     └──────────────────────────────────────────┘
                                                      → LOCK → EXPORT
```

The next step is always chosen deterministically from session state. The LLM is called only inside a step.

**Review loop (Phase 4):** every human action (approve / reject / edit / defer / answer / question changes /
revert) goes through E07. E07 records a Decision, then `refresh` re-derives hidden questions (E08),
answer-confirmed items, conflicts, ranking (E04) and the lock (E09), and re-validates the session (the
E02 invariants). `after_human_change` then returns to HUMAN_REVIEW, or moves to LOCK → EXPORT when nothing
blocks. No LLM call happens in the review loop.

**Improvements (Phase 7):** `api/routes_improvements.py`.
- **E05 readings** and **E06 scenario cards** are each one LLM call made on request. The call runs outside the
  store lock, and the result is merged in afterwards. Everything generated is an `ai_suggestion`.
- **Choosing** a reading or a scenario response goes through E07 like every other action (a reversible Decision,
  then `refresh`). A chosen scenario rule is Must implement in E09 and appears in the brief.
- **Contradictions** come from E08 `signals`:
  - Request quote vs quote: E01 flags it at extraction.
  - Answer vs quote: E07 `sync_conflicts` flags it on every refresh.
- A person settles a conflict by answering, rejecting one side, or "Both can stand" (a reversible dismissal).

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/sessions/{id}/decisions` | approve / reject / edit / defer a requirement |
| POST | `/api/sessions/{id}/decisions/{dec}/revert` | undo one decision (history kept) |
| GET | `/api/sessions/{id}/questions` | ranked queue (top 5), all questions, blockers |
| POST | `/api/sessions/{id}/questions/{qid}/answer` | answer or "Not decided yet" |
| POST | `/api/sessions/{id}/questions` | add / edit / remove / defer a question |
| GET | `/api/sessions/{id}/questions/{qid}/what-if` | preview every answer option (nothing stored) |
| POST | `/api/sessions/{id}/questions/{qid}/what-if` | preview one typed answer (nothing stored) |
| GET | `/api/sessions/{id}/scenarios/{sid}/what-if` | preview every scenario response (nothing stored) |

**Follow-up loop (2026-12-12):** after an answer, E03 `answer_gap` checks it with `knowledge/answer_checks.yaml`
(unsure words, hedges, a date or number question answered without one). If it is not enough, E07 adds an easier
follow-up (round 1: up to 4 choices, round 2: 2 choices, round 3: yes/no on one proposal; max 3 rounds). The answer
route may then make one `followup_v1` call, outside the store lock, to reword it; the rewrite is kept only if it
keeps the type, option count and length limits. Items are confirmed by answers only when no answer is still vague.

**What-if (E12):** applies each candidate answer to a deep copy of the session with the normal E07/E06 code and
diffs the result (items settled/reopened, questions hidden/shown, follow-ups, flags, conflicts, checklist, lock).
It stores nothing and calls no LLM.

Every change returns `{session, decision_id, blockers, queue}`. Refusals return 404 (unknown item), 409 (not
allowed in the current state) or 422 (bad input, or the change would break the evidence contract), and
nothing is stored.

## Components

| # | Engine | File | Kind |
|---|---|---|---|
| E01 | Requirement extraction & classification | `backend/requirement_engine/e01_extraction.py` | LLM + Python checks |
| E02 | Requirement DNA & evidence validator | `e02_evidence.py` | Python |
| E03 | Dynamic question form | `e03_question_form.py` | LLM |
| E04 | Minimum clarification ranking | `e04_ranking.py` | Deterministic |
| E05 | Parallel Reality (improvement 1) | `e05_parallel_reality.py` | LLM |
| E06 | Scenario clarification (improvement 2) | `e06_scenarios.py` | LLM + YAML bank |
| E07 | Decisions & approvals | `e07_decisions.py` | Python state |
| E08 | Dependency engine (improvement 3 with E07) | `e08_dependencies.py` | Deterministic |
| E09 | Semantic Lock | `e09_semantic_lock.py` | Deterministic |
| E10 | Brief generator | `e10_brief_generator.py` | Jinja2 |
| E11 | Orchestrator | `backend/orchestration/state_machine.py` | Python state machine |
| E12 | What-if previews (impact explorer) | `e12_what_if.py` | Deterministic (runs E07/E06 on a copy) |

LLM access goes only through `backend/shared/llm/base.py` (Gemini → Groq → Fixture fallback chain).

**Fallback rules:**
- **Rate limits (429), 5xx errors and timeouts:** back off up to 2 times (1 s, then 2 s), then move to the next provider.
- **Other errors (e.g. 401 bad key):** move to the next provider at once.
- **Output fails the schema:** retry once with the error added to the prompt, then mark the item `review_needed`.
  The chain does not fall back for this.
- **Fixture provider (saved responses):** answers only requests it has a saved response for, and the session is
  labelled `used_saved_responses`.
- **Groq reasoning models:** `GROQ_REASONING_EFFORT` is sent only when set, because other models reject it.

**Trust boundary:** every prompt wraps the request, and any text taken from it, in untrusted-data delimiters
(`wrap_untrusted`; v2 prompts). Code then checks the output (E02 quotes, E01 vague words and conflicts, Pydantic schemas).
A quote proves the words are in the request, not that the client asked for them. So E01 also runs an
**injection guard**:
- It searches the original request for instruction-like phrases from `knowledge/injection_phrases.yaml`, across
  line breaks, and widens each match to the full sentences it touches.
- Items quoted from those sentences become Unclear, with the `injection_suspect` flag. A person can still approve
  them after checking.
- The session gets a notice that the text was treated as data, not followed.
- Reworded or multi-sentence injections can still get past the list.

## Production (Phase 8)

One container (`Dockerfile`, Render free web service via `render.yaml`; listens on `$PORT`, default 7860).
- **Build:** a Node stage builds `frontend/dist`. The Python stage installs the backend, and uvicorn serves
  `/api/*` and the built frontend on the same origin.
- **Keys:** they come from the host's secrets as environment variables. No `.env` file is in the image.
- **Middleware in `main.py`:** a 64 KB body limit and security headers (CSP).
- **Rate limits:** per IP plus an overall cap, on every route that calls the LLM.

## Frontend (Phase 5)

React + TypeScript + Vite + Tailwind in `frontend/`. The browser only talks to `/api` (the Vite dev server
proxies it to :8000), so keys never reach it. `state/SessionContext.tsx` holds the server's session; every action
calls the API and replaces the local copy with the returned one. Nothing is decided in the browser.
`lib/review.ts` mirrors a few server rules (approve needs evidence, undo order) only to explain them in advance.

Screens (redesign, 2026-12-07):

- **Input page:** headline, three-step guide, request box with "Try the example", 5,000-character limit.
- **Workspace (step 2):** Confirmed/Unclear/Missing counts; conflicts and impact flags; questions grouped Missing →
  Unclear → Confirmed (`lib/questions.ts`: a question takes the most serious status among its linked items; one
  with no item counts as Missing), each with "Why this matters", a suggested answer with **Use this**, the choices,
  **Save answer** and **Not sure yet**. Answered questions can be changed. The original request with highlighted
  exact quotes stays beside the questions. A collapsed "Review all items & extras" area holds the grouped item
  list (Approve, Approve all, and Edit / Possible meanings / Decide later / Not needed under **More**), what-if
  scenarios, build rules (Semantic Lock) and history with undo.
- **Knowledge added 2026-12-07:** `opposite_terms.yaml` (answer vs request wording, E07 conflicts) and
  `project_types.yaml` (standard questions and checklist parts for a project type, used by E03 and E10).
- **Brief (step 3):** the sticky **Submit & get my brief** bar opens a dialog: preview (`lib/markdown.tsx`, React
  elements only, no HTML injection) or edit the Markdown, then copy, download `.md`, or **Download PDF**, which builds a
  real PDF file in the browser (`lib/pdf.ts`: the parsed Markdown laid out on A4 with the PDF standard fonts, no
  dependency, no print dialog). JSON download stays as a small link.
- **Guided flow (2026-12-12):** the workspace opens in "One at a time" mode (`components/GuidedFlow.tsx`,
  `lib/flow.ts`): follow-ups first, then Missing and Unclear questions taking turns (each by priority, so the
  client's own vague words are clarified early), Confirmed checks last, a scenario card every third step.
  Each step offers the suggestion with its request basis and trade-off, **Compare answers** (E12), and
  **What could … mean?** (E05). Previous / Skip / progress bar; "All questions" switches to the list.
  Animations use `motion` and follow the OS reduced-motion setting.
- **Approved design (2026-12-12):** the screens follow the team's design files (colours, mountains, waves).
  Since 2026-12-13 the landing's label tiles and "how it works" tiles float on the waves (no sticky notes). Effects live in `src/design/design.css` (`br-` classes) and `src/design/shapes.ts`; App.tsx
  switches between four screens: **landing** (`InputPage`), **analysing** (`AnalysingPage`: timed steps, real
  counts from the returned session), **review** (`WorkspacePage`: summary band, original request + evidence card,
  guided questions, Requirements list with filter and per-row actions, then Scenarios / Build rules / History
  tabs) and **brief** (`BriefPage`: warnings, the brief, Semantic Lock cards, then the editor with copy,
  `.md`, PDF and JSON). The brief screen replaces the brief dialog described above.
- **Help & guide:** a collapsible section at the bottom of every page, opened by the header's Help button.

Saved responses are labelled (rule 10). Status is always shown as text and icon, not colour alone; every screen
passes an automated axe WCAG 2.1 AA scan in `e2e/a11y.spec.ts`.
