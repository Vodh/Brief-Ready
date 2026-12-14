> **Using v0.5 (optimized workflow)?** Start with [START_HERE.md](START_HERE.md). It replaces the older setup instructions. The existing core and advanced profiles still work.

# BriefReady: integrated adaptive MVP

BriefReady takes a client request and turns it into a project spec where every requirement points back to its evidence. Along the way it:

- asks clarification questions,
- explores other ways the request could be read, plus edge-case business rules,
- records each decision a human makes, and
- produces a draft you can edit.

The four original backend components and their public interfaces are unchanged. There's also a small HTML/CSS/JavaScript interface, served from the same origin as the API, so you don't need npm, a separate frontend server or a frontend API key.

## Quick start (Windows / VS Code)

Extract the ZIP into a **new** folder and open the inner `BriefReady` directory (the one that contains `backend`, `frontend`, `tests` and `requirements.txt`).

A few things to watch for:

- **Don't** unzip this over your old working project. You'll overwrite your team's changes.
- Keep using your existing `.env` if it works and the credentials are still private.
- Don't copy a virtual environment to a different path. Virtual environments break when they're moved.

From the project root, run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q -rs
```

Already have a working virtual environment somewhere else? You can run its Python by absolute path instead of making a new one. You need Python 3.11 or newer. The offline test suite doesn't need a Gemini key.

### 1. Offline interactive demo (try this first)

```powershell
$env:BRIEFREADY_MODE = "mock"
$env:BRIEFREADY_WORKFLOW = "optimized"
$env:BRIEFREADY_USE_LANGGRAPH = "true"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000/**. The Swagger docs are at `/docs`.

A walkthrough of the demo:

1. **Load the demo.** Click **Load demo request**, then **Analyze request**. The new bakery fixture includes questions about fulfilment and launch date, a parallel-reality card and an inventory scenario. The delivery-radius question starts out inactive.
2. **Watch a question switch on.** On the fulfilment question, choose **Home delivery only**, keep **Automatically resolve direct field / scope answers** selected, and submit. The registry records your answer and the radius question becomes active.
   To see the opposite case, start a fresh demo project and pick **Pickup only**. The radius question stays inactive, and the requirement the AI suggested for it is marked not applicable.
3. **Trigger a follow-up.** On the Parallel Reality card, select **Owner approval**. Choose **Resolve selected existing details only**, tick **Order confirmation method**, and submit. A new question appears asking how long an order can stay pending.
   On a fresh project, choosing **Instant confirmation** gives you a stock-availability follow-up instead.
4. **Answer a scenario and defer a question.** When you answer a scenario, only the business rule you chose is recorded, not the technical implications it suggests. For the launch date, choose to decide later, then come back and enter a date. The original Launch date requirement should then be confirmed automatically, with your approved date as its evidence.
5. **Check everything else.** Look at the live registry, question history, Semantic Lock and deliverable checklist. Edit the Markdown draft, save it, then copy or download it. To check that data persists, copy the project ID, reload the page and load the project by its ID.

**What mock mode is and isn't.** Mock mode only accepts two inputs: the original starter bakery fixture and the new interactive bakery fixture. The UI clearly shows it's offline. The generated content comes from fixtures, but the rest is real: the Python decision and condition logic, SQLite and the API endpoints. Mock mode never calls Gemini, and live mode never quietly falls back to mock data. The original fixtures and standalone scripts are still included.

**If LangGraph won't install,** set `$env:BRIEFREADY_USE_LANGGRAPH = "false"`. This uses a reference runner with the same workflow nodes, which is useful for troubleshooting, but it is **not** a LangGraph run. Use `true` for your actual hackathon workflow.

### 2. Live mode

Stop the previous server with Ctrl+C. If you don't already have a `.env` file, copy `.env.example` to `.env` and fill in your provider keys and model IDs (START_HERE.md has the details). Keep that file private. Don't upload it, show it to guests or paste the key into the UI. No Gemini model name is hardcoded anywhere in the project.

```powershell
$env:BRIEFREADY_MODE = "live"
$env:BRIEFREADY_WORKFLOW = "optimized"
$env:BRIEFREADY_USE_LANGGRAPH = "true"
.\.venv\Scripts\python.exe -m scripts.check_shared_llm
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Go to http://127.0.0.1:8000/ and paste in a new request. Try something other than the bakery, for example a registration website for a technical festival.

How a live session works:

- **Each answer you accept runs another turn of the workflow.**
- **Gemini suggests and Python checks.** Gemini proposes questions, interpretations and scenarios, and Python validates and ranks them.
- **Approved answers record the business rule you actually picked.**
- **Some answers resolve their requirement automatically.** Direct field and scope answers do this where supported. For any other answer, choose full or detail resolution yourself.
- **Results vary from run to run.** The model's output is probabilistic. If it doesn't find a useful interpretation or scenario, it may skip generating one.
- **Saved work survives later failures.** In optimized mode, verified requirements and approved answers stay saved even if the next round of question generation fails. Retry pending questions from the workspace.
- **Early failures need a fresh retry.** If the initial extraction or the evidence critic fails, you'll need to retry the input itself. The legacy advanced and core profiles still fail the way they did before.

**Saving API calls.** To reduce API calls, set `$env:BRIEFREADY_WORKFLOW = "core"` and restart. New projects then skip the interpretation and scenario cards. Questions already saved in existing projects are kept. The core path still does extraction, evidence checking, clarification, adaptive ranking and brief generation.

Live and mock modes use separate databases, and the profile is chosen when the server starts.

## What's new in this release

- **Conditional questions** (`backend/shared/conditions.py`). There's now a safe, predictable way to say "only ask this question if…". A condition is a string holding a JSON array of exact parent option IDs, for example `'["delivery","both"]'`. Boolean parents use `"true"` or `"false"`, and a single exact option ID also works. The parent's answer has to be an approved, substantive one.
  - Anything questionable fails closed: unknown parents, free-text conditions, circular links, unapproved parents and values that don't match.
  - Inactive questions stay in the history.
  - If a candidate requirement only applies under branches that were explicitly answered "no", it's marked not applicable instead of being silently excluded.
- **Question state and ranking** (`orchestration/state.py`, `live_adapters.py`).
  - Question history is kept and conditions are evaluated.
  - Resolved or excluded questions become inactive.
  - ID clashes within the same batch are remapped.
  - Priority is recalculated as `(D+1) * impact * risk / effort`, where D is the number of distinct unresolved requirement IDs reachable through the recorded dependency links. This score is a rule of thumb, not a guarantee of the best order, and no hard implementation prerequisites are invented.
- **Clarification engine.**
  - In integrated mode, the first questions also cover unresolved details of confirmed requirements.
  - When it generates follow-ups, it sees every earlier question and approved answer, including interpretation and scenario choices.
  - The adapter filters out excluded and not-applicable requirements, and offers review questions for any gaps nothing else covers.
  - Conditions must use exact IDs.
  - AI suggestions never change approved requirements.
- **Approvals** (`decision_engine/approvals.py`).
  - Custom answers use the format `other:<text>` and are validated, where they're allowed.
  - Deferred questions can be answered later.
  - You can explicitly resolve a whole requirement or only some of its details. The original evidence is kept, values are typed and conflicts are checked.
  - Resolving a hypothetical scenario doesn't sign off a whole feature.
  - The starter's direct scope and date rules still work, now with broader launch-date wording and standalone field resolution.
  - Original evidence is kept and the existing requirement ID is reused. Unrelated unresolved details stay pending.
  - Vague or ambiguous resolutions still need a human to click an explicit control. That's on purpose: handing them to another LLM call could approve scope by mistake.
- **Semantic Lock and brief generation** (`semantic_lock.py`, `brief_generator.py`). Both now respect explicit resolutions and conditional applicability. Original evidence and decision IDs are preserved, and proposals stay separate from approved decisions.
- **Workflow graph** (`graph.py`).
  - There are three profiles: optimized, advanced and core.
  - Accepted interpretation and scenario answers can lead to adaptive follow-up questions.
  - Rejected and deferred answers are recorded, and deferred ones can be revisited.
  - Prioritization and conditions are refreshed every turn.
- **Frontend** (`frontend/`). A browser UI served by FastAPI that talks to the real endpoints. No live requirement data is hardcoded. The two demo prompt fixtures are kept deliberately separate from live generation.
- **Editable drafts** (`PUT /projects/{project_id}/brief/edit`).
  - Your Markdown edits are saved in SQLite with a revision check, kept separate from the generated scope.
  - If a later decision makes your saved edit out of date, it isn't thrown away. You can load it and reconcile it, but export uses the current generated draft by default.
  - Editing text doesn't approve scope or change the structured requirement registry.

## API

| Method | Endpoint | What it does |
|---|---|---|
| GET | `/` | Interactive browser workspace |
| GET | `/health` | Health check, plus whether the server is in live or mock mode |
| POST | `/projects` | Create a project from `{"prompt":"..."}` |
| GET | `/projects/{project_id}` | Get the saved project state |
| POST | `/projects/{project_id}/answers` | Record a typed decision |
| GET | `/projects/{project_id}/brief` | Get the structured brief, plus the generated and saved drafts |
| PUT | `/projects/{project_id}/brief/edit` | Save `{"markdown":"...","revision":"<draft_revision>"}` (send `null` to reset to the generated text) |
| GET | `/projects/{project_id}/brief/markdown` | Download your saved edit if it's current, otherwise the generated Markdown |

### Example: resolving a decision explicitly

Always use the real IDs and options your project returns. This mock example records a **whole-field** answer that the human has explicitly confirmed:

```json
{
  "id":"DEC-001",
  "question_id":"Q-DELIVERY",
  "answer":"delivery",
  "action":"approve",
  "requirement_ids":["R-DELIVERY"],
  "resolution":{"requirement_id":"R-DELIVERY","mode":"full","polarity":"include","details":[]}
}
```

For a partial answer that settles only one of a requirement's existing unresolved details:

```json
{
  "id":"DEC-002",
  "question_id":"Q-REALITY",
  "answer":"manual",
  "action":"approve",
  "requirement_ids":["R-ORDER"],
  "resolution":{"requirement_id":"R-ORDER","mode":"detail","details":["Order confirmation method"]}
}
```

**Choosing how an answer resolves**

- **Automatic resolution.** Leave out `resolution` and keep `record_only` false to get automatic resolution of direct scope or field answers.
- **Record only.** Set `record_only: true` to store the answer as its own rule without resolving anything automatically.
- **Explicit resolution.** Explicit full or detail resolution is always available.
- **Vague answers resolve nothing by themselves.** Ambiguous or compound answers aren't assumed to settle a whole requirement.
- **Grouped questions record only the rule.** They record the rule that was chosen and don't approve every linked requirement automatically.

**Defer and reject**

- `action: defer` takes `null` as its answer.
- `action: reject` also takes `null`. It doesn't exclude a feature automatically unless the question was explicitly about scope.

**Answer formats**

- Single-choice answers use option IDs.
- Multi-choice answers use an array.
- Custom answers use `other:Your text`, and only when `allow_other` is true.

**Fixing an unresolved requirement**

Earlier answers can't be undone automatically, so the decision trail stays intact. Say an earlier answer was recorded but the one requirement it's linked to is still unresolved:

1. Expand **Inactive questions & decision history**.
2. Click **Confirm linked requirement** (or **Confirm exclusion**, if that fits).

This sends the same answer again with explicit full resolution under a new decision ID. The earlier decision stays in place, and the backend refuses any attempt to change the earlier answer this way.

**General rules**

- Give every new answer its own decision ID.
- Inactive questions can't be answered.
- API errors come back as 422, 404, 409 or 503, depending on what went wrong.

## Testing and limitations

**Testing**

- `python -m pytest -q -rs` runs all the original regression tests plus the new adaptive workflow tests. The two LangGraph tests need the real package installed. `RELEASE_NOTES.md` has the exact results from the packaging environment.
- If you have Node installed, `node --check frontend/app.js` checks the JavaScript syntax. You don't need Node to run the app.
- The older READMEs from the four-person team and the backend completion notes describe the earlier version. Follow this README for run instructions.

**Still to verify locally**

- How well Gemini performs in live mode.
- Real LangGraph execution in the final version.
- Full browser interaction.

**Limitations**

- **The model can get things wrong.** It may suggest imperfect conditions, questions or implications. Validation and explicit human decisions reduce errors but don't eliminate them.
- **The condition language is deliberately small.** It handles OR over one parent's answer IDs, and parents can be chained. Arbitrary natural-language conditions can't be run.
- **Custom answers may need a follow-up** before a branch can be picked.
- **There's no free undo** for confirmed decisions.
- **It isn't ready for public use.** There's no authentication, no multi-tenant isolation and no public deployment. Keep the service on loopback (127.0.0.1), and don't use real private client information in demos.

**Before you share or submit**

- Keep `.env`, `.venv` and local SQLite files out of source ZIPs. Existing `.env` files and databases aren't included in this package.
- For event submission, follow your hackathon's rules on build windows and disclosing AI assistance.
