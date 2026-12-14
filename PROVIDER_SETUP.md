# AI provider setup

BriefReady supports three providers. Every model call goes through one adapter
(`backend/shared/llm/base.py`); no engine talks to a provider SDK directly.

| Name in `LLM_PROVIDER_ORDER` | Provider | Code | Needs |
|---|---|---|---|
| `gemini` | Google Gemini API (free tier) | `backend/shared/llm/gemini_provider.py` | `GEMINI_API_KEY` and `GEMINI_MODEL` |
| `groq` | Groq API (free tier) | `backend/shared/llm/groq_provider.py` | `GROQ_API_KEY` and `GROQ_MODEL` (plus `GROQ_REASONING_EFFORT=low` for gpt-oss models) |
| `fixture` | Saved, labelled responses (offline) | `backend/shared/llm/fixture_provider.py` | Nothing. Reads `tests/mock_data/llm_responses/` (or `FIXTURE_DIR`) |

A provider counts as configured only when **both** its key and its model are set. Unconfigured providers are
skipped, so with no keys at all the app runs on saved responses.

## 1. Create the `.env` file

From the project folder (`Brief-Ready/`):

```bash
cp .env.example .env
open -e .env        # macOS: opens it in TextEdit (or use any editor)
```

`.env` is ignored by git. Never commit it, and never paste keys into the frontend: the browser only talks to
`/api`, and keys stay on the server. Real environment variables override values in `.env`.

## 2. Gemini (Google AI Studio)

1. Sign in at **https://aistudio.google.com** and choose **Get API key → Create API key**.
2. Pick a current free-tier **Flash** model from Google's model list (free models change often, so the code never
   hard-codes one). The team used `gemini-3.5-flash-lite`.
3. In `.env`:

   ```
   GEMINI_API_KEY=your-key-here
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```

Known issue: Gemini keys in the newer `AQ.` format were rejected by Google (401) for the team. When that happens the
app falls back to Groq automatically.

## 3. Groq

1. Sign up at **https://console.groq.com** (no card needed) and create a key under **API Keys**.
2. Choose a model that supports JSON mode. The team uses `openai/gpt-oss-120b`, a reasoning model, so also set the
   reasoning effort to `low`; without it the model can return empty JSON.
3. In `.env`:

   ```
   GROQ_API_KEY=your-key-here
   GROQ_MODEL=openai/gpt-oss-120b
   GROQ_REASONING_EFFORT=low
   ```

Groq's free tier allows few tokens per minute, so several analyses in a row can hit rate limits (429).

## 4. Saved responses (`fixture`)

Saved responses answer **only the exact request they were recorded for** (matched by a SHA-256 hash of the text), so
they never return evidence for the wrong request. The repository includes saved responses for the two synthetic
requests in `tests/mock_data/requests/`: the bakery request (used by the tests) and the tech fest request (the
**Try the example** button). Any other request needs a live provider.

Whenever saved responses are used, the API marks the result and the UI says "Demo mode".

To record new saved responses from a live provider (synthetic requests only, and review the result before
committing it):

```bash
.venv/bin/python scripts/record_fixture.py tests/mock_data/requests/sample_bakery.txt tests/mock_data/llm_responses sample_bakery --provider gemini
```

## 5. Order and fallback

```
LLM_PROVIDER_ORDER=gemini,groq,fixture
```

For each AI step the chain tries the configured providers in this order:

- **Rate limit, overload or timeout** (HTTP 429, 5xx, timeout): wait and retry the same provider up to 2 times
  (`LLM_BACKOFF_SECONDS`, doubling each time), then move to the next provider.
- **Provider unavailable** (missing configuration, rejected key, or a saved response that does not match the
  request): move to the next provider straight away.
- **Output that fails the schema:** retry once on the same provider with the validation error added to the prompt.
  If it fails again, the chain stops for that step and the item is marked for review (it does **not** fall back), so
  malformed data never enters a session.

Valid responses are cached in memory by prompt and model, so repeating an identical step does not spend quota.

Useful orders:

| Goal | `LLM_PROVIDER_ORDER` |
|---|---|
| Normal use (default) | `gemini,groq,fixture` |
| Groq first | `groq,gemini,fixture` |
| Live providers only, no saved fallback | `gemini,groq` |
| Fully offline / demos / tests | `fixture` |

## 6. Check which provider is active

```bash
source .venv/bin/activate
uvicorn backend.main:app --port 8000
curl http://localhost:8000/api/health
```

`configured_providers` lists the providers with a key and model; `active_provider` is the first configured one in
order (a call can still fall back at run time); `fixture_mode` is `true` when only saved responses are available.

To check that your keys really work (this calls the APIs and uses a little quota; each test skips without a key):

```bash
pytest tests/integration/test_llm_live.py -v
```

## 7. Hosting (Render)

On Render the same settings are environment variables of the service (see `render.yaml`): `GROQ_API_KEY` and
optionally `GEMINI_API_KEY` are entered as secrets in the dashboard, and the model names and order are set in the
Blueprint. The Docker image includes the saved responses (`FIXTURE_DIR=/app/fixtures`), so the example still works
if the free quotas run out.
