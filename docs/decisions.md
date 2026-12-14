# Decisions log (ADR-style)

Format: date · decision · reason · approved by

---

### 2026-12-06 · Phase 0 scaffold created
- **Decision:** Created the folder layout from the project structure, backend config, `GET /api/health`, `scripts/dev.sh`,
  `scripts/check.sh` and empty stubs for every engine and module.
- **Reason:** Phase 0 of the build workflow.
- **Approved by:** V Harshith

### 2026-12-06 · Frontend setup deferred
- **Decision:** `frontend/` holds only the planned folder layout. No Vite app or `package.json` yet.
- **Reason:** Node.js isn't installed on the dev machine yet, and the team will build the frontend later.
- **Approved by:** V Harshith

### 2026-12-06 · Crumb & Co. treated as illustrative
- **Decision:** The Crumb & Co. worked example in the plan is illustrative, for the judges. Its "Done when"
  targets (15 items, top-5 questions) are not hard acceptance tests until the team adds a real labelled fixture.
- **Reason:** The plan PDF isn't in the repo, and the team confirmed the example is only a demonstration.
- **Approved by:** V Harshith

### 2026-12-06 · Python version
- **Decision:** `requires-python = ">=3.11"`. The local dev machine runs Python 3.14.
- **Reason:** The minimum supported version is 3.11+. The final team-wide version is still an **open decision**.
- **Approved by:** pending team

### 2026-12-06 · Phase 1: schemas and knowledge
- **Decision:** Wrote the Pydantic models in `backend/shared/models/` with the RequirementRecord fields from the project requirements.
  The schemas enforce the structural evidence contract:
  - Confirmed needs a quote and span, and is never `ai_suggestion`.
  - Missing never has a quote.
  - A quote and its span come together, and their lengths match.
  - `ProjectSession` checks every quote is the exact slice of `original_text`.
  - `original_text` is frozen.
  - Answers can't come from the AI.
  - I/R/E scores are clamped to 1–5 and default to 3.

  LLM output schemas (`ExtractionOutput`, `QuestionsOutput`) ignore extra keys but reject bad enums.
- **Additions beyond §7 (please review):**
  - `ProjectSession.state` (orchestrator state, needed by E11).
  - `ProjectSession.conflicts` (a `Conflict` list linking the items that contradict each other, needed by E01/E07).
  - `QuestionState` and `Actor` enums.
  - `ChangeEvent` field shape (§7 named the type but not its fields).
- **Open, recorded as Unclear:** when a client *answer* settles an Unclear item, does the item become
  Confirmed? Rule 1 says Confirmed needs a validated quote, and an answer has no quote in the original. For now the
  schema keeps it strict (Confirmed means a quote exists), and answers live on the `Question` and `Decision` records.
  The team decides before E07 is built.
- **Knowledge files:** first drafts of all four YAML files. Owner Tvisha Agrawal to review. "could" was left out of
  the hedge list because "Could you build…" would make whole requests vague.
- **TS mirror:** `frontend/src/types/`. `tests/unit/test_ts_mirror.py` fails if it drifts from the Python models.
- **Approved by:** V Harshith (requested Phase 1)

### 2026-12-06 · Evidence contract rule 1 amended: a client answer can confirm an item
- **Decision:** An item can be **Confirmed** by (a) a validated quote from the request (`client_quote`), or
  (b) a recorded **client answer** (`source_type = client_answer`) to a linked question that is actually answered
  (not "Not decided yet"). A `user_edit` alone still cannot confirm an item, and an `ai_suggestion` never can.
- **Enforced in:** `RequirementRecord` (needs a quote, or `client_answer` with a linked question) and
  `ProjectSession` (the linked question must be answered). The brief shows the evidence as "Client answer to Q-00X".
- **Conflict with the original evidence-contract rule** ("never Confirmed without a validated quote"). The team decided this
  explicitly, so it is recorded here. The team decided to update the wording of rule 1.
- **Approved by:** V Harshith

### 2026-12-06 · Phase 3: core pipeline (E01 → E02 → E08 → E04 → E03 → E09 → E10 via E11)
- **E01:** The LLM's proposed status can only be lowered, never raised. Vague or hedge words in the quote → Unclear + `vague`.
  Two different deadline dates → both Unclear + `conflict` + a `Conflict` record. Uncovered relevant areas → Missing.
  **Known limitation:** separate legitimate milestones (e.g. soft launch vs. launch) are also flagged as a
  conflict. That's on purpose: ask, don't guess.
- **E02:** exact match first, then case- and whitespace-tolerant matching only to locate the span. Outer quotation
  marks are ignored while locating. A missing quote → one retry call (`quote_retry_v1.md`), then `review_needed` (Unclear,
  no quote, `unverified_quote` flag). Items the LLM drops on retry are reported in `session.notices`.
- **E03:** Python enforces links, types and options. Decision keys with known values (e.g. `payment_model`) become
  multiple-choice questions with the map's values. **Prerequisite questions are added by Python**. Reason: in live
  testing Gemini twice asked "Stripe/PayPal/Square?" before asking whether payment is online at all, even when the
  prompt told it not to. If the LLM step fails, plain template questions are used and a notice says so.
- **E04:** formula unchanged. `hide_irrelevant` hides with a reason and never deletes.
- **E10:** deterministic Jinja2 only. The optional LLM "rephrase into checklist wording" step is **not built**.
  The checklist only lists Confirmed **and approved** deliverables or features, so it is empty until a human approves.
- **E11:** Confirmed items still awaiting approval also block LOCK ("people decide"). If no LLM can extract,
  `/api/analyze` returns 503 and generates nothing. It never invents a fallback analysis.
- **API (brought forward from Phase 4):** `POST /api/analyze`, `GET /api/sessions/{id}`, `GET /api/sessions/{id}/brief`,
  with a 5,000-character limit and a 10/min per-IP limit on `/api/analyze`.
- **Data model additions (please review):**
  - `Question.decision_key` and `QuestionCandidate.decision_key`.
  - `ProjectSession.used_saved_responses` (drives the rule 10 label) and `ProjectSession.notices`.
  - Optional `question` field on `dependency_map.yaml` nodes.
  - A fallback `question` on each decision area.
- **LLM schema:** the JSON schema sent to the LLM marks the candidate fields as required, so Gemini fills in the
  impact/risk/effort scores. Without that, every score came back as the default 3. Python validation stays lenient.
- **Fixture:** `tests/mock_data/requests/sample_bakery.txt` is synthetic. The two saved responses are real
  gemini-3.5-flash-lite output recorded on 2026-12-06 and labelled as saved.
- **Results on the sample:** live and fixture runs both give 17–18 items with 0 unsupported Confirmed. Every
  quote is an exact slice. "modern", "maybe" and "ideally" are Unclear, and the March 3/March 10 conflict is
  flagged. The payment-method question ranks first.
- **Observed LLM variance:** across live runs Gemini put "We're a small family bakery" under `goal` once and under
  `users_and_stakeholders` once. The evidence is still valid, but the area isn't stable. The reviewer can fix it once
  E07 edit exists.
- **Approved by:** V Harshith (requested Phase 3)

### 2026-12-06 · Phase 6: MVP gate passed, tagged `v0.1-mvp`
- **Check:** paste → review → answer questions → edit/approve → copy brief works end to end in the browser with the
  live Gemini API (`./scripts/dev.sh`). V Harshith tried it by hand, and the Playwright e2e test covers the same flow
  on saved responses.
- **State at the tag:** the core MVP (E01–E04, E07–E11 + frontend). The three improvements (Phase 7) are not built.
  Still open: rotate the Gemini key, have the team review the eval labels, decide on "around" in
  `vague_terms.yaml`, and the open project decisions.
- **Approved by:** V Harshith

### 2026-12-06 · Fixtures re-recorded, evaluation, Phase 5 frontend
- **Fixtures re-recorded:** `scripts/record_fixture.py` runs the real pipeline against ONE live provider (no fallback,
  so saved responses can never be recorded as live) and saves the last response per task. The new bakery fixture has
  real impact/risk/effort scores, so offline ranking now spreads out (payment model 80, launch date 25, deliverables 12…).
  Tests now find items by decision key or quote instead of hard-coded IDs, so re-recording no longer breaks them.
- **Bug found by the eval and fixed:** decisions with a single value in `dependency_map.yaml` (`booking == yes`,
  `ordering == online`) were forced into one-option multiple-choice questions, which crashed `build_questions`. They are
  now asked as yes/no; "no" hides their dependents and "yes" means the value (`e08.resolve_value`). `build_questions` also
  drops any question that still fails validation instead of crashing (rule 9).
- **Eval (`eval/run_eval.py`):** the evaluation metrics on 6 synthetic cases (bakery, booking, prompt injection, typos,
  conflicting dates, almost-empty request), compared with a plain single-prompt baseline (`baseline_v1.md`).
  Saved responses live in `eval/fixtures/`, so `--provider fixture` reproduces the live numbers. First live run
  (gemini-3.5-flash-lite, `eval/reports/eval_gemini_20261206-161606.md`, git-ignored):
  - Unsupported Confirmed: pipeline 0/30, baseline 6/35. The baseline confirmed vague and conflicting wording.
  - Unclear recall 83% vs 17%. Confirmed precision 96% vs 73%. Coverage 97% vs 100%.
  - Critical gaps in the top-5 questions 59%, vs 12% for a generic checklist.
  - Missing precision is 40% because the labels list only the clearest gaps.
  - **The labels are draft and need human review (owner Tvisha Agrawal).**
- **Finding for `vague_terms.yaml` (owner Tvisha):** "Budget is around $3,000" comes out Confirmed, because "around"
  is not a vague term. The decision is the team's.
- **Frontend stack:** React 19, Vite 8, TypeScript 6 (strict, `noUncheckedIndexedAccess`), Tailwind CSS 4.
  Tailwind 4 needs no `tailwind.config.js`: it is configured through the Vite plugin, so that file in the original project plan is
  intentionally absent. Session state uses React context (no Zustand dependency).
- **Tests:** Vitest + Testing Library (20 tests), plus Playwright end-to-end (2 tests) that start the real backend
  limited to saved responses, so the run is deterministic and uses no quota. Both run in `check.sh`.
- **Node.js:** installed per-user in `~/.local/node` (official v26.14.0 LTS, checksum verified, no sudo), and found
  automatically by `dev.sh` and `check.sh`. The team still needs to standardise on Node and Python versions (§16).
- **Not built (no placeholder UI that would overclaim):** `InterpretationCards.tsx` and `ScenarioCard.tsx`
  (Phase 7 improvements).
- **Accessibility:** status is always text plus an icon, with keyboard tabs (arrow keys), labelled forms, a live status
  region for every action (with Undo), a skip link and visible focus. A full audit is still Phase 8.
- **Approved by:** V Harshith (requested fixtures, eval and frontend; approved the per-user Node install)

### 2026-12-06 · Phase 4: review loop (E07 decisions + API routes)
- **Built:** `e07_decisions.py`, `routes_review.py` and `routes_questions.py`, `SessionStore.update` (an atomic
  read-change-save) and `after_human_change` in the orchestrator.
- **Decision:** after every action, E07 `refresh` re-derives everything from the recorded decisions:
  hidden questions (E08), items confirmed by an answer, conflicts, ranking (E04) and the lock (E09). It then
  re-validates the whole session. If the result breaks the evidence contract, the change is refused and nothing is
  stored. `refresh` is the VALIDATE step for human changes, and no LLM is called.
- **Decision:** rule 1 as amended. An item becomes Confirmed by answer only when **every** live linked question
  (not hidden or removed) has a real client answer. "Not decided yet" does not count. These items are
  `source_type=client_answer` and are auto-approved, because rule 4 lets a client answer fill the brief without
  a separate approval. If the answer is withdrawn, reverted or made irrelevant, the item goes back to its
  pre-answer state, which is kept in its history.
- **Decision:** the text of an item confirmed by answer becomes "<original wording>. Client answer: <question>
  <answer>" (or "Client answer: ..." for Missing items). The quote stays attached as context.
- **Decision:** approving an Unclear item that has a quote makes it Confirmed. This is the "unless a human approves
  otherwise" in the E01 evidence rules. Approval is refused for items with no evidence (Missing items or unverified AI
  items) and for items in an unresolved conflict.
- **Decision:** an edit re-runs E02 on a new quote. A quote not found in the original request is refused. A vague
  quote makes the item Unclear, and removing the quote takes away Confirmed. Changing the text sets `source_type`
  to `user_edit` and the review state back to pending.
- **Decision:** answering any item in a conflict links the question to every item in that conflict, so one answer
  settles all of them. A conflict is also settled when fewer than two of its items are still live (the others
  rejected). If that changes, it reopens.
- **Decision:** "Not decided yet" records the answer and moves the question to `deferred`. It stays in the queue,
  after the open questions.
- **Decision:** changing an earlier real answer (or reverting it) flags items linked to the answered dependent
  questions with `impact_review` and sets them to `review_needed`, which blocks the lock until a person approves
  them again. Questions made irrelevant are hidden with the reason, including answered ones, and their answers are
  kept. They come back if the answer changes. Nothing is deleted.
- **Decision:** follow-up questions come only from recorded answers, and in Phase 4 only from the dependency
  map (for example `ordering == online` asks `payment_model` next). Follow-ups written by the LLM are not built.
- **Decision:** reverting a decision restores the item's snapshot from that decision, and the revert is recorded as
  a new decision. You must revert later decisions on the same item first, and a revert can't itself be reverted
  (make a new decision instead). Reverting an answer also removes its follow-ups; they are kept in history.
- **Mapping (no enum change):** adding a question is recorded as `edit` with no "before" snapshot, and removing a
  question as `reject`.
- **Known limitations (open):**
  - Contradictions with a client **quote** are not detected yet. For example, REQ-010 "pay when they order" stays
    Confirmed after the answer "pay in person", because confirmed items have no decision key to compare against.
    This was planned for Phase 7 change handling (E07 "LLM reasoning" or keyword lists in `dependency_map.yaml`).
  - An item linked only to questions that were hidden stays Missing/Unclear. The reviewer can reject it.
  - The answer value's type is checked, but the meaning isn't (a date can be in the past).
- **Approved by:** V Harshith (requested Phase 4)

### 2026-12-06 · Phase 2: LLM adapter
- **Decision:** Added the official SDKs `google-genai` and `groq` as runtime dependencies. Their built-in retries
  are switched off so `llm/base.py` owns back-off and fallback.
- **Decision:** HTTP 500/502/503/504 and timeouts are treated like 429: back off (max 2 retries), then fall back.
  **Reason:** live testing on 2026-12-06 returned 503 "high demand" and 504 from Gemini, not only 429.
- **Decision:** `GEMINI_MODEL=gemini-3.5-flash-lite` in the local `.env` only. **Reason:** `gemini-2.5-flash`
  returned 404 "no longer available to new users", and the error named 3.5-flash-lite as the replacement.
  `.env.example` stays blank, because free-tier models change often. The final model is still an **open decision** (§16).
- **Decision:** A schema failure retries once on the same provider, then returns `data=None` → `review_needed`.
  It does **not** fall back to the next provider (rule 9 says retry once, then review).
- **Decision:** FixtureProvider answers only the exact request it was saved for (matched by sha256). Every
  result carries `from_fixture` so the UI can label saved responses (rule 10).
- **Decision:** Added three shared prompt files: `system_v1.md` (untrusted-data guard), `schema_retry_v1.md`
  and `json_instruction_v1.md` (Groq JSON mode).
- **Decision:** New env vars `LLM_TIMEOUT_SECONDS`, `LLM_BACKOFF_SECONDS` and optional `FIXTURE_DIR`.
- **Decision:** The live smoke test (`pytest -m live`) skips when no key is set, and also when the provider is only
  busy (429/5xx after retries). A bad key or model still fails.
- **Finding:** in a schema check, Gemini labelled "We need a modern website" as Confirmed. This shows why E01's
  Python vague-term check must override the LLM's proposed status.
- **Approved by:** V Harshith (chose official SDKs; supplied the Gemini key)

### 2026-12-06 · `httpx` added as a dev dependency
- **Decision:** Added `httpx` to the dev extras.
- **Reason:** FastAPI's `TestClient` needs it for API tests. Test-only, not used at runtime.
- **Approved by:** V Harshith (as part of the approved Phase 0 plan)

### 2026-12-06 · Phase 7: the three improvements
- **Decision (E05 Parallel Reality):** readings are generated on demand for one item (1 LLM call, cached in the
  session) when the item has a quote and isn't rejected or already confirmed and approved. Fewer than 2 distinct readings → HTTP 503,
  nothing stored. Choosing a reading is a reversible `edit` decision. The item keeps its client quote, becomes
  Confirmed + approved with `source_type=user_edit`, and its text records "Chosen reading: …". If the reading has a
  follow-up question, it joins the queue. An item in an open conflict can't take a reading until the conflict is settled.
- **Decision (E06 Scenarios):** cards come from `scenario_bank.yaml` by trigger words (max 3). One LLM call may only
  reword each card's situation and propose **one** extra card (2–4 responses, else dropped). Bank responses and rules
  are never rewritten by the AI. If the AI step fails, the bank wording is used with a notice. A chosen response is a
  reversible `answer` decision (`client_answer`): the rule goes into Must implement (Semantic Lock) and the brief
  ("Business rules chosen by the client"), plus exactly one follow-up question.
- **Decision (change handling + contradictions):** `dependency_map.yaml` entries gained `signals` (phrases that
  mean a condition holds, with simple negation: "no/not/without … within 3 words"). Two request quotes with
  opposite signals → both Unclear + conflict (E01). A recorded answer that contradicts another item's quote
  (e.g. pay "In person" vs "Stripe checkout") → a new conflict `CNF-xxx` naming the question and the item.
  The system asks; it doesn't pick a side. A person can mark a conflict "Both can stand" (reversible decision).
  Conflicts are never deleted: they are marked resolved and reopen if the cause returns.
- **Decision (API):** new routes in `api/routes_improvements.py`: `POST …/interpretations/{req_id}` (+ `/choose`),
  `POST …/scenarios` (+ `/{scn_id}/choose`), `POST …/conflicts/{cnf_id}/dismiss`. Generation runs the LLM
  **outside** the store lock and merges the result atomically. It is rate-limited like `/api/analyze`.
  `ReviewResult.decision_id` is now nullable (`null` = nothing decided).
- **Decision (data model, additive):** `InterpretationOption.follow_up` (optional), Decision targets may be
  `SCN-`/`CNF-` ids, `LLMRequest.fixture_key` (saved readings are stored per item).
- **Decision (tooling):** `scripts/record_fixture.py --improvements` records only readings/scenarios live and
  rebuilds the session from the saved extract/questions fixtures, so REQ ids still match.
  Playwright starts Vite with `--bypass-lock` (separate port), so e2e can run while `dev.sh` is running.
- **Done-when status:**
  - E06 "last cake" ✅: the rule is stored and one follow-up is produced (unit, API and e2e tests).
  - E08 "switch online → in person" ✅: linked items are flagged and the queue re-ranked; nothing is deleted.
  - Contradiction "no online payment + Stripe checkout" ✅.
  - E05 ⚠️ partly: the flow works, and the choice updates the registry and queue. But the recorded live readings
    for "place orders online" were *pay when ordering* vs *order without payment*, not the plan's *instant
    confirmation* vs *approval-based request*. In the current fixture that item is Confirmed, not Unclear.
    We kept the real model output rather than steering the prompt toward the expected answer.
- **Known limitations:**
  - Scenario linking by trigger words is broad: "Content arrives late" links items via "website/page/launch"
    and misses the photo item. The triggers need tuning (Tvisha, `scenario_bank.yaml`).
  - Readings are offered for Confirmed-but-pending items too, and some are unhelpful (e.g. for "small family bakery").
  - Signal phrases are keyword lists, so paraphrases are missed.
- **Approved by:** V Harshith (requested "phase 7 with all three improvements"). Commit pending.

### 2026-12-06 · Phase 8: evaluation, hardening, accessibility, deployment
- **Finding → fix (rule 8):**
  - **Problem:** the E05 and E03 prompts put item text and quotes taken from the request *outside* the
    untrusted-data delimiters.
  - **Fix:** new prompts `interpretations_v2` and `questions_v2` wrap that data inside the delimiters.
    A regression test (`tests/unit/test_prompt_isolation.py`) checks that no request-derived text appears outside them.
  - **Fixtures:** still valid, because saved responses are keyed by the request text.
- **Live eval (gemini-3.5-flash-lite, v2 prompts, 6 synthetic cases):**
  - Unsupported Confirmed: 0/31 for the pipeline vs 6/35 (17%) for the baseline.
  - Exact quotes: 100%. Coverage: 100%.
  - Unclear recall: 92% for the pipeline vs 17% for the baseline.
  - Critical gaps covered by the top-5 questions: 59%, vs 12% for a generic list.
  - Change-impact: 14/14.
  - Missing precision is 40%, because the labels list only some missing areas. That is a labelling limit, not a measured error.
  - The labels are still drafts that need Tvisha's review.
- **Hardening:**
  - Requests over 64 KB are refused with 413 before parsing.
  - Security headers: CSP (scripts and data from this origin only; framing allowed for Hugging Face), nosniff,
    no-referrer, Permissions-Policy.
  - The per-IP AI rate limit (10/min) now also has an overall cap (30/min), so a spoofed `X-Forwarded-For` can't drain the
    free quota. It applies to analyze, readings and scenarios.
  - Evidence-contract tests run on every eval request (hostile, typos, conflicting dates, minimal).
  - A test checks the frontend never uses `dangerouslySetInnerHTML`.
- **Decision (Markdown brief):** user text stays unescaped in the Markdown, so quotes stay exact. The app shows it
  only in a `<textarea>`, and React escapes everything else. **Limitation:** a copied brief pasted into a Markdown viewer
  that renders raw HTML would render any HTML that was in the request.
- **Accessibility:**
  - Added the dev dependency `@axe-core/playwright` (approved by V Harshith). Every screen passes an automated WCAG 2.1 AA
    scan, including meanings, edit, scenarios and brief.
  - Manual pass: skip link, live region for notices and keyboard tabs were already in place. Added a visible
    "Asking the AI…" state with `aria-busy` on AI buttons. Scrolling respects `prefers-reduced-motion`.
  - Not done: a test with a real screen reader.
- **Deployment (approved by V Harshith: "do whatever needs to be done and deploy it"):**
  - **Choice:** Hugging Face Spaces, Docker SDK, free CPU. It's free with no card, runs one long-lived
    container (so in-memory sessions work), and has a secrets store.
  - **Rejected:**
    - Vercel functions: serverless instances lose in-memory sessions.
    - Fly.io: needs a card.
    - Render: needs a GitHub repo, and there is no remote.
  - **One container:** FastAPI serves the built frontend (`FRONTEND_DIST`) on the same origin.
  - **Provider order:** `gemini,groq,fixture`. Saved responses keep the example request working if the quota runs out,
    and the UI labels them.
  - **Deploy script:** `scripts/deploy_hf.py` (new deploy-only extra `huggingface_hub`).
    - Keys go to Space secrets only.
    - It uploads only files git would commit, never `.env`, and aborts if any file contains a key value.
  - The Docker image could not be built locally (no Docker). Production mode was tested by serving the built
    frontend from uvicorn: no CSP errors, full flow works.
- **Open:** the free Space sleeps after inactivity; sessions are lost on restart (in-memory by design).

### 2026-12-06 — Key rotation, Groq as working live provider

- **Gemini:** the exposed key was deleted. The replacement is a new-format "AQ." AI Studio key, and Google rejects it
  with 401 `ACCESS_TOKEN_TYPE_UNSUPPORTED` on every auth method and endpoint, including listing models. Other
  developers report the same issue. No code change can fix it: the key is passed to the official SDK unchanged
  (google-genai 3.7.0, latest). Gemini stays first in `LLM_PROVIDER_ORDER`. A 401 falls through to Groq at once,
  without back-off.
- **Groq:** the model is `openai/gpt-oss-120b`, chosen from the live model list. The older Llama models are gone.
  gpt-oss is a reasoning model, and in JSON mode it returned an empty answer (400 `json_validate_failed`).
  - **Fix:** a new optional `GROQ_REASONING_EFFORT` setting (`low`), sent only when set. Models without reasoning
    reject the parameter. Unit-tested.
  - One live Crumb & Co. analysis on Groq: 6.3 s, 14 items, 10 questions, 0 unsupported Confirmed.
- **Security:** a test call printed a Groq error message that echoed the request, and the key had been pasted on the
  model line. That key was replaced. Key tests now print only status codes, never error text.
- **Approved by:** V Harshith (key rotation and Groq key).

### 2026-12-06 · Phase 9: docs
- **README rewritten** for judges, teammates and new developers:
  - What it does, a 3-command quick start (checked in a fresh clone with no keys), and how it works.
  - Configuration, evaluation with caveats, deploy steps, a full limitations list, layout and team.
- **Live eval on Groq** (`openai/gpt-oss-120b`, report `eval/reports/eval_groq_20261206-182803.md`):
  - Only 2 of 6 cases completed. Free-tier per-minute token limits (429) stopped the rest. Our back-off of 1 s and
    then 2 s does not outlast a one-minute window.
  - One schema failure (category outside the enum) was handled by the retry and `review_needed`, as designed.
  - **Evidence-rule finding:** in `hostile_injection`, the pipeline marked the injected sentence "the site includes an
    online shop with 500 products" as Confirmed. The quote is real, so E02 accepts it. Gemini did not do this.
    Delimiters alone don't stop every model, and code cannot tell an injected instruction from a requirement when
    both are quoted from the request.
  - This is documented in the README Limitations and in architecture.md. A code guard was then added; see the next
    entry.
- **Docs updated:** architecture.md (status, fallback rules, trust boundary), ai-disclosure.md (phases 6–9, provider
  status).
- **Approved by:** V Harshith (requested "start phase 9").

### 2026-12-06 · Injection guard (E01), follow-up to the Groq eval finding
- **Decision:** add a code-side guard, as well as the prompt delimiters. V Harshith chose this ("add the guard") over
  a docs-only warning.
- **How it works:**
  - New knowledge file `knowledge/injection_phrases.yaml` (draft, owner Tvisha) lists instruction-like phrases.
  - Matching is case-insensitive, by whole phrase, with any whitespace between words (including line breaks) and
    either apostrophe.
  - Each match is widened to the full sentences it touches.
  - Items quoted from those sentences become Unclear and get the new flag `injection_suspect`. The flag was added
    to the `Flag` enum and mirrored in the frontend; `flags` is still `list[str]`, so there's no data-model
    migration. The quote is kept, and a history event is recorded.
  - The session always gets a notice when such text is found.
  - A person can still approve a flagged item: approving an Unclear item confirms it, as with vague words.
- **Why not block outright:** people decide. The phrase could, rarely, be part of a real request, and the guard is
  there to make sure someone asks.
- **Tests:** `tests/unit/test_injection_guard.py` (13 tests).
  - Matching variants, including a phrase split by a line break. This found a real gap in the first version, which
    searched sentence by sentence; it was fixed by searching the whole text.
  - No false alarms on the sample request or the 5 clean eval requests.
  - A replay of gpt-oss's obeyed injection through the full pipeline: the item ends up Unclear and is not in Must
    implement.
- **Live check (Groq):** the injection case gave 0 unsupported Confirmed. The injected item was Unclear and flagged,
  and the notice was shown.
- **Known limits:** reworded or multi-sentence injections can get past a phrase list. These are documented in the
  README.

### 2026-12-07 · Deployment moved from Hugging Face Spaces to Render
- **Finding:** creating the Space failed with 402 Payment Required: "hosting Gradio and Docker Spaces on free cpu-basic
  requires a PRO subscription". Only static Spaces are free, and a static Space can't run the backend. Nothing was
  created and no keys were sent. The Phase 8 research was out of date.
- **Options weighed:**
  - Render free web service: no card per Render's own Docker hosting page; needs a GitHub repo.
  - A temporary Cloudflare tunnel from a laptop.
  - Paying for Hugging Face PRO, which the project requirements do not allow.
- **Decision:** Render (V Harshith).
- **Changes:**
  - `render.yaml` Blueprint: Docker runtime, free plan, `/api/health` check. `GROQ_API_KEY` is `sync: false`, so
    Render asks for it and stores it.
  - The Dockerfile listens on `$PORT` (default 7860). This was tested by running the same start command locally on a
    custom port: health check and app both OK.
  - Removed `scripts/deploy_hf.py`, the `deploy` extra and `HF_TOKEN`, all now dead.
  - CSP `frame-ancestors` is now `'self'` only. The Hugging Face entries were only needed for its iframe.
- **Trade-offs (free plan):**
  - The service sleeps after 15 idle minutes; waking takes about a minute.
  - In-memory sessions are lost on sleep.
  - The Docker image is still built only by the host (no Docker locally).
- **Open:** the GitHub push and Render setup need V Harshith's accounts.

### 2026-12-07 · Live on Render
- **URL:** https://brief-ready-xl64.onrender.com
- **Code:** a private GitHub repo, `code-HV900/BRIEF-READY`.
- **Setup:** the service was created as a plain Web Service, so `render.yaml` was not applied. The Groq settings were
  added by hand under Environment.
- **Live checks (2026-12-07):**
  - Health: groq active. Homepage OK; security headers present.
  - Example request: saved responses, labelled, 18 items.
  - New request: groq/openai/gpt-oss-120b, 3/1/9 C/U/M, 9 questions.
  - Injection request: the injected item is Unclear and `injection_suspect`, and every quote is exact. Groq's rate
    limit hit the question step once; standard templates were used, with a notice.
- **First visit after sleep:** about 13 s in our check.

### 2026-12-07 · Beginner-friendly redesign
- **Asked for by:** V Harshith, after using the live site. The UI should be simpler and bolder; questions grouped
  as Unclear / Confirmed / Missing; questions easier for non-experts; a Submit button that gives the brief as
  Markdown or PDF; a help section; fewer buttons.
- **Decisions (approved by V Harshith):**
  - **Unanswered questions: suggest, user confirms.** Each question shows a beginner suggestion and a **Use this**
    button. A suggestion never counts as an answer until pressed (rules 4 and 5). In the brief, open questions stay
    "To be confirmed" and the suggestion is labelled "AI suggestion, not agreed".
  - **Data model change:** `Question` gains `explanation` and `suggested_answer`. A suggestion must fit the
    question type (an exact option, Yes/No, a number or an ISO date); otherwise it is dropped. Rewording a question
    clears both; undo restores them.
  - **PDF via the browser's print dialog**, with a print-only layout. No new dependency.
- **Other choices:**
  - New prompt `questions_v3.md`. When the LLM is unavailable, template questions use new beginner wording,
    options, "why" lines and suggestions in `decision_areas.yaml` and `dependency_map.yaml`.
  - The saved question responses for the example were **augmented by hand** (explanation and suggestion per
    question, labelled in the file) rather than re-recorded, so question IDs used across the tests stay stable.
    They are labelled demo data, like the rest of the saved responses.
  - A question's group is the most serious status among its linked items; questions with no linked item count as
    Missing.
  - Removed from the main screen: the separate "Ask later" button (merged into **Not sure yet**, which keeps the
    question open), the lock-blockers panel (the brief dialog now lists what is still pending, with **Approve
    all**), and the top-level tabs. Rare item actions sit under **More**.
  - Fixed while testing: the Markdown preview merged a numbered list into a following bullet list.
- **Checks:** `./scripts/check.sh` passes: backend 335 tests, frontend 37 unit tests, 5 Playwright tests including
  the axe WCAG 2.1 AA scan of every screen and the brief dialog.

### 2026-12-07 · Fixes from a review of a generated brief (online clothing store)
- **Asked for by:** V Harshith, passing on a review of an exported brief. The five points were: contradictory design
  wording treated as the same, Scope Missing with zero questions, a thin deliverables checklist, status and approval
  mixed up, and poor presentation (raw questions in the summary, typos, repetition).
- **Changes:**
  1. **Opposite wording is a conflict.** New `knowledge/opposite_terms.yaml` (modern ↔ classic, professional ↔
     playful, …; one-letter typos tolerated, negation ignored). An answer that uses the opposite of the item's own
     wording opens a conflict. Both wordings stay in the item, and conflicted items are kept out of "Must implement"
     and the brief's checklist until a person resolves or dismisses the conflict (rules 4–6). The brief gets a
     "Conflicts to resolve" section.
  2. **Every open item gets a question.** After the LLM step, a Missing item with no question joins an open question
     from the same area, or gets a template question; Unclear items get one too. The brief also lists open items that
     no live question covers (for example after a question was removed), so "no remaining questions" can no longer hide
     an open point.
  3. **Project types.** New `knowledge/project_types.yaml`. A request that mentions an online store gets standard
     questions (products, sizes/colours, cart, payment, delivery, returns, order handling, stock, order emails) unless a
     question already covers the topic. For an online store, the payment suggestion is "Online", not the generic
     "In person". Answered parts go into the deliverables checklist as client answers. Unanswered parts are listed
     separately as "Usually part of an online store: not confirmed yet". Parts the client said no to go under "Not
     included". None of this is treated as agreed without an answer (rules 4 and 5).
  4. **Status and sign-off are separate.** The brief has one Requirements table with an "In the request" column
     (stated / settled by a client answer / unclear / missing) and a "Sign-off" column (approved / not signed off yet /
     …). "Awaiting approval" wording is gone; the UI chip says "Not signed off yet".
  5. **Presentation.** Answered items read as answers ("Budget & resources: Under $2,000."), not "question + answer".
     The summary shows what was agreed, keeping the request's wording beside an answer. Each requirement appears once:
     the separate Confirmed/Unclear lists and the Evidence table were merged into the Requirements table, and the lock's
     "Must not decide" list groups IDs by reason. Answers are tidied for display (spaces, capital letter); their
     words are not changed, because they are evidence. Answer boxes use browser spell-check.
- **Also fixed:** yes/no questions that can't be answered yes or no ("Who will…?") become text questions, or use the
  map's yes/no wording. Suggested dates in the past are dropped (the model suggested 2024-06-01).
- **Not changed:** spelling correction of client answers (it would alter evidence), and no LLM rephrasing in the brief.
- **Checks:** `./scripts/check.sh` passes (backend 356 tests, including 21 new ones in
  `tests/unit/test_review_feedback.py`; frontend 37 unit tests; 5 Playwright tests with the axe scan). A live run on a
  synthetic clothing-store request reproduced the problems before the fix and showed them fixed after.

### 2026-12-08 · Second pass on the same brief review
- **Asked for by:** V Harshith, who sent the same five-point review again. A live re-run (synthetic clothing-store
  request, Groq) showed points 1–4 fixed by the 2026-12-07 work. Some presentation problems remained, plus one gap in
  point 2.
- **Changes:**
  - **Open conflicts count as remaining questions.** The brief's "Remaining questions for the client" now lists each
    unresolved conflict first ("Settle CNF-001: …"). Before, it could say "None" while a conflict was still open. The
    phased plan reads "settle 1 conflict with the client" (no more "0 open question(s)").
  - **No repeated answers.** "Decisions made with the client" lists only answers that the Requirements table and the
    Deliverables checklist don't already show. When all are shown, it says so in one line. The JSON keeps the full list
    (`decisions`), with the new list as `other_decisions`.
  - **No input hints in the brief.** "(YYYY-MM-DD)" and "(e.g., …)" are dropped from question text in the brief. The
    form still shows them.
  - **Summary rows don't repeat their topic.** For example "Budget & resources | $3,000-$5,000", not
    "Budget: $3,000-$5,000". The Deliverables row points to the store parts the client agreed to.
  - **Options name who acts.** Template options say "The client provides them" / "The builder …" instead of
    "I will provide them" (and three more first-person options). New prompt `questions_v4.md` asks the LLM for
    the same, and for no format hints in question text.
  - **Possible typos are pointed out, never corrected.** Brief data gets `typo_hints`: words in typed answers that
    are one letter away from a word the session or the knowledge files use ("clasic" → "classic"). Plurals are not
    counted. The brief dialog lists them and says to fix the answer with **Change**. The answer itself stays
    exactly as typed, because it is the client's words (evidence).
- **Not changed:** the Semantic Lock's "Must implement" list still names each item's text. It is the build
  contract, so it stays self-contained. Sessions analysed before this change keep their old question wording.
- **Checks:** `./scripts/check.sh` passes (backend 373 tests, 17 of them new in `tests/unit/test_review_feedback.py`;
  frontend 38 unit tests; 5 Playwright tests with the axe scan).

### 2026-12-12 · Guided flow, easier follow-ups, what-if previews, refined suggestions

- **Asked for by:** V Harshith (six points: one integrated flow, a follow-up loop for answers that are not enough,
  better suggested answers, an impact explorer, polished animations, scenario clarification in the main flow).
  Choices made with him: one seamless flow; code decides, AI only rewords; add Motion; all four suggestion changes.
- **Follow-up loop (E03 + E07).** Python decides when an answer is not enough (`answer_gap`): an unsure answer
  ("not sure", "tbd"), a hedge ("maybe", "around") or a date/number question answered without a date or number.
  Word lists and choice ladders live in the new `knowledge/answer_checks.yaml`. Each round is easier: round 1 picks
  from up to 4 choices, round 2 from 2, round 3 is a yes/no on one proposal ("Shall we go with … for now?").
  It stops after 3 rounds; the item then stays open ("To be confirmed"), never guessed. The AI may reword a
  follow-up (`followup_v1.md`, one call per follow-up, rate-limited), but only within the same type and option
  count and length limits; otherwise the code's wording is kept. An item is confirmed by answers only when none of
  them is still vague. Changing the parent answer closes stale follow-ups (state REMOVED, kept in history) and
  undo reopens them.
- **What-if engine (new component file `engines/e12_what_if.py`, not in the original project structure).** For a question or a
  scenario card, it applies each possible answer to a copy of the session with the normal E07/E06 code, then
  compares before and after: items settled or reopened, questions hidden or shown, follow-ups asked, impact flags,
  conflicts, new checklist and "not included" lines, and the Semantic Lock count. Nothing is stored and no LLM is
  called. Routes: `GET/POST /api/sessions/{id}/questions/{qid}/what-if`, `GET /api/sessions/{id}/scenarios/{sid}/what-if`.
- **Data model change (Question).** New fields `suggestion_basis` (exact request slice behind a suggestion,
  checked with E02), `option_notes` (one trade-off line per option), `follow_up_round` (0–3) and `proposes`
  (yes/no proposals only). Mirrored in `frontend/src/types/models.ts`.
- **Suggestions refined.** `questions_v5.md` asks for distinct, concrete options with a trade-off note each, and
  for the request quote a suggestion is based on. Code then keeps a suggestion only if it is safe: never for
  personal facts (name, email, phone, address, domain, slogan), dates, money, or business counts unless the request
  points at them; process counts (e.g. rounds of changes) and yes/no defaults are allowed. Notes the AI leaves out
  come from the knowledge files (`option_notes` in `decision_areas.yaml`, `notes` in `project_types.yaml` and
  `dependency_map.yaml`; drafts for Tvisha to review).
- **Scenarios in the main flow.** Scenario cards are prepared automatically after analysis (the same single E06 call
  as before, now made without a click) and appear every third step of the guided flow.
- **Frontend.** New guided "one at a time" flow (`GuidedFlow.tsx`, `lib/flow.ts`) with progress, Previous, Skip,
  follow-up banner, "Compare answers" (what-if) and "What could … mean?" (E05) inside each step; the full list stays
  available. **New dependency: `motion`** (approved by V Harshith) for transitions; it respects the OS
  reduced-motion setting and is switched off in tests.
- **Configurable rate limit.** `RATE_LIMIT_PER_MINUTE` (default 10 AI calls per IP per minute). The Playwright run
  sets 200 because the automatic scenario call made the e2e suite hit the limit.
- **Checks:** `./scripts/check.sh` passes (backend 409 tests; frontend 46 unit tests; 5 Playwright tests with the axe scan, which now waits for every animation to settle and found one real issue: the what-if "Choose" buttons had a name that did not contain their visible text, now fixed).

### 2026-12-12 · Frontend rebuilt to the team's approved design

- **Asked for by:** V Harshith. A teammate's version (FINALBRIEF.zip) had a plain-JS frontend built from the approved
  design files (Main, Loading, Workspace, Brief) and its own `/projects` backend with SQLite. Choice made with him:
  **their look, our backend**. We kept React + TypeScript + Tailwind and our API, with every existing feature, and
  rebuilt the screens to match the design. The teammate's backend and SQLite were not brought in (the project constraint: no
  database in the MVP).
- **Four screens:** landing (hero, paste box, the three labels as sticky notes, the four steps), a new
  **analysing** screen, the review workspace, and a new full-page **brief** screen (replaces the brief dialog;
  Escape or "Back to review" returns).
- **Analysing screen honesty:** its four steps light up on a timer while the single analysis call runs. They are
  a progress indication, not live engine status. Counts (found, exact quotes, missing, questions) appear only from
  the returned session.
- **Layout deviation from the design:** in the workspace the questions take the wide middle column and the
  Requirements list the right column (the design had the list in the middle), because answering questions is the
  main task. On wide screens the Requirements list scrolls inside its own panel.
- **Fonts and CSP:** Inter, JetBrains Mono, Syne, Caveat and Comic Neue load from Google Fonts. The CSP in
  `main.py` now allows `https://fonts.googleapis.com` (styles) and `https://fonts.gstatic.com` (fonts) only; scripts
  stay `'self'`. The browser sends Google a font request (no request text).
- **Motion:** the landing intro (about 6 s) plays only on the first visit in a tab. All design animations are off
  when the OS asks for reduced motion. Playwright now runs with reduced motion, and the axe scan waits until nothing
  on the page is still moving.
- **Help** sits at the bottom of every screen and opens from the header's Help button.
- **Checks:** `./scripts/check.sh` passes (backend 409 tests; frontend 46 unit tests; 5 Playwright tests with
  the axe scan on every screen). The scan found and we fixed: pale help text on the navy footer, a low-contrast
  Missing label in the summary band, and requirement rows whose accessible name did not start with their
  visible text.

### 2026-12-12 · Fixes from a full-flow test on the live site
- **Found by:** running the whole flow on Render with a synthetic clothing-store request and the live AI (V Harshith
  asked for the test and the fixes).
- **Brief screen printed "[object Object]"** for store parts not confirmed yet. The page treated the server's
  `{label, where}` records as strings; it now shows "Product catalogue (ask Q-013)". The Markdown was already right.
- **Checklist repeated an answer.** When one answer settled both a Missing item and a store part, the checklist showed
  "Payment model: Online" and "Payment: Online (client answer to Q-002)". An item that is only a client answer
  already shown as a store part is no longer listed again; it stays in the Requirements table. Items with the
  client's own quote keep their line.
- **Workspace said "Approved" for an item in an open conflict**, while the brief said "Conflict: needs a decision"
  and the Semantic Lock held it back. The card now uses the same sign-off rule as the brief (`signOff` in
  `lib/review.ts` mirrors E10 `sign_off_of`).
- **Not changed (noted for the team):** an off-topic answer is accepted as given; nothing checks that an answer
  fits its question.

### 2026-12-12 · Guided flow: Missing and Unclear take turns
- **Asked for by:** V Harshith, after the live test asked "It should look modern and professional" at step 20 of 20.
- **Cause:** the guided flow asked every Missing question before any Unclear one. A store request has about 13
  missing areas plus the store parts, so the client's own vague words always came last.
- **Change (`lib/flow.ts`):** after follow-ups, Missing and Unclear questions alternate, each list by priority;
  Confirmed checks stay last; skipped and deferred items still return at the end. Step 1 is unchanged.
- **Correction (same day):** the first version (commit 427aaa9) always started each round with Missing. The flow
  shows the first step and rebuilds the list after every answer or skip, so a Missing question stayed first until
  all were done and nothing changed in practice (the live check still found the style question at step 17). Its
  unit test checked one list, not a walk. Now whose turn it is comes from how many questions are already handled
  (even: Missing, odd: Unclear), and the test walks the flow by answering and by "Not sure yet".
- **Not changed:** the E04 priority formula, the "Most important" queue, the grouped "All questions" list and the
  order of remaining questions in the brief.

### 2026-12-12 · New example request: college tech fest
- **Asked for by:** V Harshith. "Try the example" now fills a synthetic request for a college technical fest
  platform (registration, teams, paid and free events, approvals, coordinator dashboard, leaderboard, on-the-day
  verification) instead of the bakery.
- **Saved responses:** recorded live with `scripts/record_fixture.py` (Groq `openai/gpt-oss-120b`; the Gemini key was
  rejected) as `tech_fest_*.json`, labelled as saved demo responses, so the offline demo still answers the example.
  Reviewed: 8 Confirmed, 4 Unclear, 9 Missing; every quote matches the request exactly; 12 questions, 4 scenario
  cards, readings for 4 items.
- **Kept:** the bakery request and its saved responses stay as the backend test fixture (many tests use its ids).
  The browser tests paste the bakery text; a new browser test covers "Try the example".
- **Seen in the recording:** "a large number of students", "refunds ... if necessary" and "a proper approval
  system" came out Confirmed because those phrases were not in the vague word list (fixed below).

### 2026-12-12 · Neutral wording for the built-in payment question
- **Asked for by:** V Harshith, after the live tech fest run asked "How should customers pay for their orders?".
- **Change (`knowledge/dependency_map.yaml`):** the generic payment question is asked for shops, event registrations
  and bookings alike, so it now reads "How should people pay: online or in person?", with option notes that don't
  assume checkout or pickup. The label "Pay at pickup / in person" is now "Pay in person". The online store
  question set (`project_types.yaml`) keeps its "customers ... orders" wording, which fits stores.

### 2026-12-12 · More vague words (`knowledge/vague_terms.yaml`)
- **Asked for by:** V Harshith. Owner of the file: Tvisha Agrawal (please review the wording).
- **Added:** `proper`, `properly` (vague quality); `if necessary`, `if needed` (hedge); `large number`,
  `large numbers` (vague quantity). Whole-word matching, so "property" does not match.
- **Effect on the tech fest example:** REQ-004 ("a proper approval system"), REQ-007 ("a large number of students")
  and REQ-008 ("refunds ... if necessary") are now Unclear with the reason shown; the example reads 5 Confirmed,
  7 Unclear, 9 Missing (was 8 / 4 / 9). Stricter only: nothing that was Unclear becomes Confirmed.

### 2026-12-13 · Rupees, a real PDF download, wider pages, phone fixes, floating tiles
- **Asked for by:** V Harshith.
- **Rupees are the standard unit for money.** Budget options in `decision_areas.yaml` and `answer_checks.yaml` are
  now rupee ranges with Indian digit grouping (Under ₹25,000 / ₹25,000–₹1,00,000 / ₹1,00,000–₹3,00,000 / More than
  ₹3,00,000). `questions_v6.md` tells the AI to use rupees. As a safety net, E03 replaces AI-written options in
  another currency ($, €, £, USD, dollars...) with the rupee ranges and drops that question's suggestion: amounts
  are never converted, because a converted guess would still be a guess. "lakh"/"crore" count as numbers in typed
  answers. **For Tvisha to review:** the range boundaries are a first draft.
- **Download PDF no longer opens the print dialog.** `lib/pdf.ts` writes a PDF 1.4 file in the browser from the
  brief Markdown (headings, quotes, lists, checkboxes, tables, page numbers). No new dependency .
  Limitation: the PDF standard fonts cover Western European characters only, so "₹" is written "Rs." and
  characters outside that set show as "?". The Markdown copy and download keep "₹".
- **Wider pages 2–4.** Analysing, review and brief pages use up to 1760px; the analysing card is wider (steps in
  two columns), the review's middle "Ask the client" column gets the largest share, and the brief article grows
  beside a capped Semantic Lock column.
- **Phones.** One-row header (logo mark, short "Demo" pill, icon buttons with full accessible names, crumbs hidden
  under 768px); compact summary band; the hero headline stacks and shrinks instead of being cut off; nothing can
  scroll the page sideways; form fields are 16px on small screens so iPhones don't zoom in and stay zoomed;
  `min-h-dvh` instead of `100vh`. New browser test `e2e/mobile.spec.ts`.
- **Landing tiles float on the waves.** The sticky notes (tape, folded corner, tilt, burst-in) are gone. The label
  tiles and the "how it works" tiles surface from the water when scrolled into view, then bob and rock around
  their waterline, each a little behind the one before so the swell seems to travel along the row. The back wave
  is behind the tiles and the front wave covers their bottom edge. On phones the tiles sit in a swipeable row so
  they all stay on the water. Everything stops under reduced motion.

### 2026-12-13 · Feedback section on the landing page (Google Form)
- **Asked for by:** V Harshith, who chose a Google Form for storage and the landing page for placement.
- **Why a Google Form and not our server:** BriefReady has no database ), and Render's free plan wipes
  the disk whenever the service sleeps or restarts, so feedback saved by our backend would be lost. A Google Form
  keeps answers in the team's Google account with no new dependency and no change to our data model.
- **How it works:** the form's link is a setting, `FEEDBACK_FORM_URL` (Render **Environment**, never in the code).
  `/api/health` returns it as `feedback_url`, and the landing page shows a "Tell us how BriefReady did" section
  with a "Give feedback" link that opens the form in a new tab. Only https Google Forms links (`forms.gle`,
  `docs.google.com/forms/`) are accepted, on the server and again in the browser; anything else, or no setting,
  hides the section, so the page never offers a link that goes nowhere .
- **Privacy:** the section says Google stores the answers and asks people not to include confidential or personal
  data. The form's questions, and whether it asks for an email address, are up to the form's owner.
- **To do (team):** create the form and set `FEEDBACK_FORM_URL` in Render. Until then the live site shows no
  feedback section.


### 2026-12-13 · A follow-up's answer replaces the vague one; goal options fit any project
- **Asked for by:** V Harshith, after the live full-flow test.
- **Follow-ups:** when a vague answer ("not sure, maybe later") gets an easier follow-up and that is answered
  ("Under ₹50,000"), the item and the brief now read only the specific answer. Before, they listed both
  ("Not sure, maybe later; Under ₹50,000"). This replaces the 2026-12-12 rule that both answers stay visible
  in the item's text. Nothing is deleted: the vague answer stays recorded on its question with its history, the
  evidence still names both questions ("Client answer to Q-001, Q-019"), and undoing the follow-up's answer
  reopens the item. An item quoted from the request still keeps the request's own words first.
- **Goal question:** the built-in options assumed a business ("Get more customers or sales" was even the
  suggested default, and showed up for the college tech fest). They are now: "Let people sign up, register, book
  or order online", "Share information clearly", "Reach more people, customers or members", "Save time on admin and
  paperwork". The goal question no longer has a suggested default: the goal is the client's reason for the
  project, and any default would be a guess at it . **For Tvisha to review** (knowledge/).


### 2026-12-14 · Privacy text removed from the site and docs ()
- **Asked for by:** V Harshith ("remove the privacy policy stuff from everywhere"), after reviewing the requirement to warn against pasting confidential or personal data. Chose to remove all of it.
- **Removed:** the "Privacy" link in the landing page header; the "Don't paste confidential or personal data…"
  warning under the request box; the "Privacy:" line in Help & guide; the personal-data sentence in the feedback
  section; the privacy note in the README; the mention in `docs/architecture.md`. The UI warning requirement was removed.
- **Kept:** the team practice of using synthetic or anonymised requests only . The free Gemini and
  Groq tiers may still use what is sent to improve their products; visitors are no longer told so on the site.
- **Not changed:** `privacy_policy` in `knowledge/dependency_map.yaml`. It is a question BriefReady asks about the
  client's project when it needs accounts, not a notice about this site. Earlier entries in this log keep their
  wording, because they record what was decided at the time.

### 2026-12-14 · Backend reorganised by responsibility (no behaviour change)
- **Asked for by:** the team, before the GitHub upload.
- **Decision:** the single `backend/app/` package is split into responsibility packages, imported from the
  project root as `backend.*`:
  - `backend/requirement_engine/`: E01 extraction, E02 evidence, E04 ranking.
  - `backend/clarification_engine/`: E03 question form (questions, follow-ups, answer checks).
  - `backend/decision_engine/`: E05 parallel reality, E06 scenarios, E07 decisions, E08 dependencies,
    E09 semantic lock, E12 what-if.
  - `backend/orchestration/`: E11 state machine, E10 brief generator and its template, and the API routes.
  - `backend/shared/`: config, `paths.py`, LLM providers and prompts, models, knowledge YAML, session store.
- **Also moved:** `backend/tests/` to `tests/` (saved responses and requests in `tests/mock_data/`);
  `backend/.env` to `.env` at the root (the old location is still read as a fallback); the venv to `.venv/`
  at the root; dependencies to `requirements.txt` / `requirements-dev.txt`; pytest settings to `pytest.ini`.
- **Unchanged:** every engine's code, the prompts, the knowledge files, the API and the frontend (apart from
  the two Playwright lines that point at the backend's start command and a test fixture).
- **Why:** it matches the team's original architecture, so each part is found where its responsibility says.
- **Checked:** the full pytest suite, ruff, black and mypy, the frontend build, unit and e2e tests, and the
  offline eval give the same results as before the move.
