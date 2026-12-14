# BriefReady (Team Alt F4)

> No assumptions disguised as requirements.

BriefReady turns one vague project request into an evidence-backed, editable brief for freelancers and small teams.
**AI reads. Code checks. People decide.**

**Live demo:** https://brief-ready-xl64.onrender.com. It runs on a free plan: the first visit after 15 idle minutes takes
about a minute to wake up. Use synthetic requests only.

You paste one client request. BriefReady:

1. Keeps the original text unchanged and shows it next to the review.
2. Splits it into small requirements. Each one gets a stable ID (`REQ-001`), an exact quote from the request, and a
   label: **Confirmed**, **Unclear** or **Missing**.
3. Asks plain-language clarifying questions, grouped as **Missing**, **Unclear** and **Confirmed**, with the most
   important ones marked. Each question says why it matters and offers a beginner-friendly suggested answer. The
   suggestion counts only if you press **Use this**.
4. Lets you approve, reject, defer or edit each item and record the client's answers. Every action can be undone.
5. **Submit & get my brief** opens an editable brief with a checklist, acceptance criteria and a **Semantic Lock**
   (Must implement, Must not implement, Must not decide without approval). Copy it, or download it as Markdown or as a
   PDF file (built in the browser; rupee amounts read "Rs." in the PDF). Unanswered questions stay "To be confirmed", with the suggestion shown
   as "AI suggestion, not agreed".

A **Help & guide** section at the bottom of every page (or the **❓ Help** button in the header) explains each step and
every button.

## Quick start (macOS)

Needs **Python 3.11+** and **Node.js 22.22 or newer** (24 LTS recommended; the frontend test tools require it). With [Homebrew](https://brew.sh):

```bash
brew install python@3.13 node          # skip if you already have both
```

Then, from the project folder (`Brief-Ready/`):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt     # backend + test tools
cp .env.example .env                    # optional: add a free Gemini or Groq key (see PROVIDER_SETUP.md)
(cd frontend && npm ci)                 # frontend packages, exactly as locked in package-lock.json
./scripts/dev.sh                        # backend on :8000 + frontend on :5173
```

Open **http://localhost:5173**. Stop both servers with `Ctrl+C`.

You don't need a key to try it. Click **Try the example** (a synthetic request for a college tech fest platform) and,
without a working key, the app runs on saved model responses. The app says so on screen. Any other request needs a
live provider.

## How it works

```
paste ─► EXTRACT (LLM) ─► VALIDATE (code) ─► REGISTER ─► CLARIFY (LLM questions, ranked by code)
                                  ▲                                │
                                  └──── HUMAN_REVIEW (you) ◄───────┘ ─► LOCK ─► EXPORT (brief)
```

- **The LLM only proposes.** One call extracts candidate requirements and one call writes questions. Python code
  then checks every quote character by character against the original request and fixes or rejects its position.
- **Nothing is Confirmed without proof.** An item is Confirmed only with a validated exact quote or a recorded
  client answer. Vague words ("modern", "soon", "maybe") keep an item Unclear. Missing items never get a quote.
- **AI suggestions are labelled.** Every record says where it came from: client quote, client answer, user edit or
  AI suggestion. Only the first three can reach the brief. Suggested answers to questions are never filled in for
  you: an unanswered question stays "To be confirmed" in the brief, with the suggestion labelled as not agreed.
- **Changes never delete.** When an answer changes, the items that depend on it are flagged for review. History is kept.
- **The request is untrusted data.** It is wrapped in delimiters in every prompt. The LLM has no tools and takes no
  actions. If the request contains text that looks like an instruction to the AI ("ignore all previous
  instructions"), code marks any item quoted from that sentence as Unclear and flags it for review.

Three extra features build on this core. Each one is a reversible decision:

- **Meanings (Parallel Reality):** two or three possible readings of an item. You choose the one the client meant.
- **Scenarios:** "two customers order the last cake" style cards. The client's choice becomes a business rule plus
  one follow-up question.
- **Contradictions and change impact:** an answer that conflicts with the request is flagged. Changing a key decision,
  such as online payment versus paying in person, flags the items that depend on it.
- **What-if previews:** "Compare answers" shows what each possible answer would change (items settled, questions
  no longer needed, conflicts, checklist lines) before anything is recorded.
- **Easier follow-ups:** when an answer is too vague ("not sure", "maybe in summer"), code asks an easier follow-up:
  choices, then two choices, then a yes/no proposal. After three rounds the point stays open.

The workspace walks through all of this one step at a time; "All questions" shows the full list instead.

The 11 components, the API and the production setup are described in [docs/architecture.md](docs/architecture.md).

## Architecture

The backend is a FastAPI app split by responsibility. Every module is imported from the project root as
`backend.<package>.<module>`, so **run all commands from `Brief-Ready/`**.

| Package | Responsibility | Modules |
|---|---|---|
| `backend/requirement_engine/` | Turn the request into evidence-backed requirements and rank what to ask | E01 `e01_extraction.py` (extraction, Confirmed/Unclear/Missing, injection guard), E02 `e02_evidence.py` (quote validation, stable IDs), E04 `e04_ranking.py` (question priority) |
| `backend/clarification_engine/` | Build and check the clarifying questions | E03 `e03_question_form.py` (question form, suggestions, follow-ups for vague answers, answer checks) |
| `backend/decision_engine/` | Record and reason about decisions | E05 `e05_parallel_reality.py` (meanings), E06 `e06_scenarios.py`, E07 `e07_decisions.py` (approve/reject/defer/edit/undo, conflicts), E08 `e08_dependencies.py` (change impact), E09 `e09_semantic_lock.py`, E12 `e12_what_if.py` (previews) |
| `backend/orchestration/` | Run the workflow and serve it | E11 `state_machine.py`, E10 `e10_brief_generator.py` + `templates/brief.md.j2`, and the API routes in `api/` |
| `backend/shared/` | Everything the engines share | `config.py` (settings from `.env`), `paths.py`, `llm/` (Gemini, Groq and saved-response providers, the fallback chain, versioned prompts), `models/` (Pydantic models and enums), `knowledge/` (YAML), `store/session_store.py` (in-memory sessions) |

`backend/main.py` is the FastAPI entry point: it mounts the routes, CORS, request-size limits and security headers,
and in production also serves the built frontend. The frontend (`frontend/`) is a React + TypeScript + Vite app. In
development Vite proxies `/api` to the backend, so the browser never sees an API key.

The 11 components, the API and the production setup are described in [docs/architecture.md](docs/architecture.md).

## Folder structure

```
Brief-Ready/
├── README.md · PROVIDER_SETUP.md
├── requirements.txt          # backend runtime dependencies
├── requirements-dev.txt      # + pytest, httpx, ruff, black, mypy
├── pyproject.toml            # ruff / black / mypy settings
├── pytest.ini                # test settings (run pytest from the root)
├── .env.example · .gitignore · .dockerignore · Dockerfile · render.yaml
├── backend/
│   ├── main.py
│   ├── requirement_engine/   # E01, E02, E04
│   ├── clarification_engine/ # E03
│   ├── decision_engine/      # E05, E06, E07, E08, E09, E12
│   ├── orchestration/        # E11 state machine, E10 brief generator, templates/, api/
│   └── shared/               # config, paths, llm/ (+ prompts/), models/, knowledge/, store/
├── frontend/                 # React + TypeScript + Vite app, unit tests, e2e/ (Playwright)
├── tests/
│   ├── conftest.py · helpers.py
│   ├── unit/                 # one test file per engine and shared module
│   ├── integration/          # API, pipeline, hardening, eval and live-provider tests
│   └── mock_data/            # requests/ and llm_responses/ (saved responses; also the demo fallback)
├── eval/                     # dataset/, fixtures/, reports/, run_eval.py
├── data/                     # reserved for runtime data (sessions are in memory today)
├── docs/                     # architecture, decisions, prompts
└── scripts/                  # dev.sh, check.sh, record_fixture.py
```

## Configuration

Settings live in **`.env` in the project root**, which git ignores. Copy [.env.example](.env.example) to start. Real
environment variables override the file. (An older `backend/.env` is still read if it exists.)

| Setting | What it does |
|---|---|
| `LLM_PROVIDER_ORDER` | Default `gemini,groq,fixture`. Each provider is tried in turn: on a rate limit (429) the app backs off up to 2 times, then moves to the next. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Free key from Google AI Studio. |
| `GROQ_API_KEY`, `GROQ_MODEL` | Free key from console.groq.com (no card needed). We use `openai/gpt-oss-120b`. Its free tier allows few tokens per minute; see Limitations. |
| `GROQ_REASONING_EFFORT` | Set to `low` for reasoning models such as gpt-oss. Without it they can return empty JSON. |

Step-by-step key setup, model choice and how the fallback works: **[PROVIDER_SETUP.md](PROVIDER_SETUP.md)**.

Model names are never hard-coded. Free-tier models change often, so check each provider's current list.

## Running the parts separately (macOS)

Activate the venv first in each terminal: `source .venv/bin/activate` (from `Brief-Ready/`).

```bash
# Backend only (API on http://localhost:8000, docs at /docs)
uvicorn backend.main:app --reload --port 8000

# Frontend only (http://localhost:5173, proxies /api to :8000)
cd frontend && npm run dev

# Offline demo: force the saved responses even if .env has keys
LLM_PROVIDER_ORDER=fixture uvicorn backend.main:app --port 8000

# Production-style: one server for the API and the built app (http://localhost:7860)
(cd frontend && npm run build)
FRONTEND_DIST=frontend/dist uvicorn backend.main:app --port 7860
```

## Tests

```bash
source .venv/bin/activate
pytest -q                                    # backend: unit + integration (no keys needed)
pytest tests/integration/test_llm_live.py -v # live provider check (uses quota; skips without keys)

cd frontend
npm run lint && npm run typecheck && npm run test   # frontend lint, types and unit tests
npx playwright install chromium                     # once: browser for the e2e tests
npm run e2e                                         # browser tests + accessibility scan (saved responses)
cd ..

./scripts/check.sh                           # everything above, in order
```

The backend and e2e tests use saved responses (`LLM_PROVIDER_ORDER=fixture` or the fixture provider directly), so
they need no API key and spend no quota.

## Evaluation

`eval/run_eval.py` runs the pipeline and a plain single-prompt baseline on 6 synthetic, hand-labelled requests. They
include a prompt-injection attempt, typos, conflicting dates and an almost empty request.

```bash
.venv/bin/python eval/run_eval.py --provider fixture   # or gemini / groq (live)
```

Live run on Gemini (gemini-3.5-flash-lite), 2026-12-06:

| Metric | BriefReady | Single prompt |
|---|---|---|
| Confirmed items without real support (target 0) | **0 of 31** | 6 of 35 (17%) |
| Exact quotes | 100% | 100% |
| Unclear items found (recall) | 92% | 17% |
| Critical gaps covered by the top 5 questions | 59% | 12% (generic list) |
| Change-impact flags correct | 14 of 14 | n/a |

Read these numbers with care:

- The labels are drafts written with AI help and still need human review.
- Six requests is a small set.
- Missing precision is 40%, mostly because the labels list only some missing areas.
- We have not measured time or cost saved.

A live run on Groq (`openai/gpt-oss-120b`) on the same day was less reliable:

- **Only 2 of the 6 requests completed.** The free tier's per-minute token limit stopped the others.
- **The prompt-injection case broke the evidence rules.** The model extracted the injected sentence ("the site
  includes an online shop with 500 products") as a Confirmed requirement. The quote check passed it, because those
  words really are in the request. Gemini did not do this.
- On the 2 completed requests, there were 0 unsupported Confirmed items for the bakery request (5 Confirmed).
- **Fix:** we added an injection guard in code (see How it works). A live rerun of the injection case on Groq showed
  the injected item as Unclear and flagged, with 0 unsupported Confirmed items.

Full reports are written to `eval/reports/`.

## Deploy (Render, free)

The repository includes a Render Blueprint ([render.yaml](render.yaml)). It describes one free web service built from
the [Dockerfile](Dockerfile): one container serving the API and the app.

1. Push this repository to GitHub. A private repository works.
2. At dashboard.render.com, choose **New → Blueprint** and select the repository.
3. When Render asks for `GROQ_API_KEY`, paste your Groq key. Keys are stored in Render, never in the repository.
   To use Gemini as well, add `GEMINI_API_KEY` later under the service's **Environment** settings.
4. Click **Apply**. Render builds the image, and the app runs at `https://<service-name>.onrender.com`.

If you create the service as a plain **Web Service** instead of a Blueprint, Render ignores `render.yaml`. Add
`GROQ_API_KEY`, `GROQ_MODEL` and `GROQ_REASONING_EFFORT` under **Environment** yourself. The other settings are built
into the image.

**Feedback section (optional).** The landing page can link to a Google Form where visitors say what they think of
the site. Create the form in Google Forms, copy its share link (`https://forms.gle/...` or
`https://docs.google.com/forms/...`), and set it as `FEEDBACK_FORM_URL` under the service's **Environment**
settings. Render restarts the service, and the "Tell us how BriefReady did" section appears above the footer.
Without it, or with any link that is not a Google Form, the section stays hidden. Answers are stored in the form
owner's Google account, not by BriefReady.

Notes on the free plan:
- The service sleeps after 15 minutes without visits, and the next visit takes about a minute to wake it.
- Sessions live in memory, so they are lost when the service sleeps or restarts.
- Hugging Face Spaces was the first choice, but Docker Spaces now need a paid plan (see docs/decisions.md).

**Docker (any host).** The same image runs anywhere:

```bash
docker build -t briefready .
docker run --rm -p 7860:7860 --env-file .env briefready   # http://localhost:7860
```

## Limitations

Known gaps, so nobody assumes more than is built:

- **The free hosting sleeps.** On Render's free plan, the first visit after 15 idle minutes takes about a minute, and
  sessions are lost when it sleeps.
- **Gemini keys in the new "AQ." format are rejected by Google** (401) for us. Others report the same. The app falls
  back to Groq automatically.
- **Groq's free tier is rate-limited.** gpt-oss-120b allows few tokens per minute. Several analyses in quick
  succession hit 429 errors, and the app's short back-off does not wait out the one-minute window.
- **The injection guard is a phrase list.** It catches common wordings like "ignore all previous instructions", in
  the same sentence as the injected item. A reworded instruction, or one spread over several sentences, can still get
  through if the model obeys it. The phrase list is in `backend/shared/knowledge/injection_phrases.yaml`. Review
  Confirmed items before you approve them.
- **Sessions live in memory.** A restart or the 2-hour timeout loses them. There are no accounts and no database, on purpose.
- **Text input only**, in English, up to 5,000 characters.
- **Meanings (E05) only partly meets its target example.** The model's readings for "place orders online" differ from
  the plan's *instant confirmation vs approval-based request*. We kept the real output instead of steering the prompt.
- **Readings are also offered for Confirmed items that are still pending**, and some are not useful.
- **Scenario cards are linked to items by trigger words**, which is too broad. The trigger words need tuning.
- **Contradictions are found by keyword lists**, so paraphrases are missed. Opposite style words ("modern" vs
  "classic") come from a short hand-made list in `backend/shared/knowledge/opposite_terms.yaml`, which tolerates one-letter
  typos but not synonyms.
- **Project types are a hand-made list.** Only online stores get extra standard questions so far
  (`backend/shared/knowledge/project_types.yaml`); other kinds of project rely on the AI's questions plus one question per
  open item.
- **Client answers are not spell-corrected.** They are evidence, so their words are kept. Answer boxes use the
  browser's spell-check, and the brief can be edited before export.
- **Two different dates are always flagged as a conflict**, even legitimate milestones (soft launch vs launch). Asking
  is the intended behaviour.
- **"Vague answer" detection is a word list** (`backend/shared/knowledge/answer_checks.yaml`). It catches "not sure",
  "maybe" and date or number questions answered without one, not every unhelpful answer.
- **What-if previews show direct effects only** (one level of dependencies, the same as the rest of the app).
- **Answers are type-checked but not sense-checked.** For example, a client can answer with a date in the past.
  (Suggested dates in the past are dropped.)
- **The copied Markdown brief keeps the request text unescaped**, so quotes stay exact. A Markdown viewer that renders
  raw HTML would render any HTML that was in the request.
- **Accessibility:** every screen passes an automated WCAG 2.1 AA scan and works by keyboard. It has not been tested
  with a real screen reader yet.
- **Evaluation labels are drafts.** See the Evaluation section above.

Reasons and dates for every decision are in [docs/decisions.md](docs/decisions.md).

## Docs


- [PROVIDER_SETUP.md](PROVIDER_SETUP.md): Gemini, Groq and saved-response setup
- [docs/architecture.md](docs/architecture.md): components, data flow, API, production setup
- [docs/decisions.md](docs/decisions.md): every decision with date, reason and approver
- [docs/prompts.md](docs/prompts.md): prompt versions and why they changed
- [docs/ai-disclosure.md](docs/ai-disclosure.md): every AI tool, API and library used

## Team

| Member | Role |
|---|---|
| Vilohit Pandey | Project lead and product strategy |
| Vihaan Saha | Implementation and feasibility |
| Tvisha Agrawal | Research and innovation |
| V Harshith | Product workflow and feature design |
