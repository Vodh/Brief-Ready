# BriefReady

**Team Alt F4 | Hackathon Round 2 | v0.5**

BriefReady helps developers turn vague client requests into clear, evidence-backed project briefs. Clients often know what they want to build but haven't worked out the details. Instead of leaving developers to guess, we built a tool that asks the right questions, records client decisions and generates an editable brief.

## What it does

- **Requirement analysis:** Separates confirmed, unclear and missing requirements, with evidence from the original request.
- **Adaptive questions:** Uses previous answers to generate and prioritize relevant follow-up questions.
- **Parallel Reality:** Explores different interpretations of an ambiguous requirement so the client can choose the intended one.
- **Scenario-based clarification:** Helps clients decide how the application should handle edge cases.
- **Decision tracking and Semantic Lock:** Records approvals, rejections and deferred decisions, and separates approved scope from exclusions and items needing approval.
- **Brief generation:** Produces an editable Markdown brief, structured JSON and a deliverable checklist. Projects can be saved and reopened.

## Tech stack

Python, FastAPI, LangGraph and SQLite for the backend; HTML, CSS and JavaScript for the frontend. The AI gateway supports Groq, Gemini, OpenRouter and optional local inference through Ollama. FastAPI serves the frontend directly, so Node.js and a separate frontend server are not required.

## Getting started

You'll need **Python 3.11 or newer**. Clone the repository or extract the project ZIP, then open the folder containing `requirements.txt` in VS Code.

Run these commands in PowerShell from the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Option 1: Offline demo (no API key needed)

```powershell
$env:BRIEFREADY_MODE = "mock"
$env:BRIEFREADY_WORKFLOW = "optimized"
$env:BRIEFREADY_USE_LANGGRAPH = "true"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/), click **Load demo request**, then **Analyze request**. Try answering the fulfilment question, choosing an alternative interpretation and deferring a launch date before answering it later.

Mock mode supports two predefined bakery examples. AI-generated content is fixture-based, but decision handling, conditional logic, the API and database are real. It does not analyze arbitrary new prompts.

### Option 2: Live AI mode

Stop the offline server with `Ctrl+C` and open a fresh terminal so previous environment overrides do not affect the configuration.

Create a `.env` file if you don't already have one:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit the existing settings in `.env`:

```dotenv
BRIEFREADY_MODE=live
BRIEFREADY_WORKFLOW=optimized
BRIEFREADY_USE_LANGGRAPH=true
BRIEFREADY_LLM_CACHE=true
BRIEFREADY_LLM_PROVIDERS=groq,gemini
GROQ_API_KEY=your_groq_key
GROQ_MODEL=openai/gpt-oss-20b
GEMINI_API_KEY=your_gemini_key
GEMINI_MODEL=your_available_gemini_model_id
```

Use your own or privately supplied evaluation credentials. At least one working provider is needed; leave unused provider credentials blank and adjust the provider list if necessary. The gateway tries configured providers in order. OpenRouter and Ollama are optional alternatives; see `.env.example` and `PROVIDER_SETUP.md` for their settings.

Check the AI connection and start the server:

```powershell
.\.venv\Scripts\python.exe -m scripts.check_shared_llm
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in your browser. Do not open the HTML file directly.

## How to use BriefReady

1. Paste a client request and analyze it.
2. Review the requirements and answer clarification questions.
3. Explore alternative realities and edge cases where available.
4. Approve, reject or defer decisions. Review the updated evidence and scope.
5. Edit, save, copy or download the generated brief. Keep the project ID to reopen it later.

## Workflow modes

| Mode | Description |
| --- | --- |
| `optimized` | Recommended. Combines clarification, interpretation and scenario generation, reducing initial logical AI calls from up to five to three (excluding retries). |
| `core` | Lighter workflow without automatic Parallel Reality or scenario generation; eligible items can still be explored on demand. |
| `advanced` | Original workflow with separate AI calls for each stage. |

Optimized mode preserves verified requirements and accepted decisions if later question generation fails. Use **Retry pending AI questions** to resume. Initial extraction and evidence verification still need to succeed. The optional local cache reuses identical validated responses for up to 24 hours to reduce repeated API calls.

## Project structure

| Folder | Purpose |
| --- | --- |
| `backend/` | Requirement analysis, clarification, decisions, orchestration and API |
| `frontend/` | Browser interface |
| `scripts/` | AI connection checks and standalone utilities |
| `tests/` | Automated regression tests |
| `data/` | Local databases and cache, created during use |

Interactive API documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). Server health check: `/health`.

## Testing

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs
```

The packaged v0.5 test run reported 129 passed and 3 skipped (LangGraph was unavailable in that environment). The offline suite does not require API credentials. Live AI responses, browser interactions and LangGraph execution should also be checked locally.

## Current limitations

This is a hackathon MVP, not a production service. AI-generated questions can be repetitive or inconsistent, and final briefs may still need manual reconciliation of approved decisions and blocked items. Review the scope before building from the export. Cloud providers have rate limits; live mode never silently substitutes mock responses.

There is no authentication or multi-tenant isolation yet. Run locally, use sample client data, and never commit `.env`, `.venv`, SQLite databases or cached client responses. GitHub Pages alone cannot run the Python backend.
