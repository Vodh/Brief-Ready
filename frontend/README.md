# Frontend

React + TypeScript (strict) + Vite + Tailwind CSS 4. The browser only calls `/api`. In development, Vite proxies it
to the backend on :8000 (set `BRIEFREADY_API` to change the target), so API keys never reach the browser.

```bash
npm install
npm run dev        # http://localhost:5173 (start the backend first, or use ../scripts/dev.sh)
npm run lint       # ESLint + Prettier
npm run typecheck
npm run test       # Vitest
npm run e2e        # Playwright: starts its own backend on saved responses (:8010) and Vite (:5180)
```

`src/test/sample-session.json` is a real session from the backend pipeline on saved responses. Regenerate it after
model changes:

```bash
cd ../backend && .venv/bin/python -c "import json; from app.orchestrator.state_machine import analyze, blockers; \
from app.engines import e04_ranking as e04; from tests.helpers import fixture_chain, SAMPLE_TEXT; \
s = analyze(SAMPLE_TEXT, fixture_chain(), 'test-session', 5000); \
open('../frontend/src/test/sample-session.json', 'w').write(json.dumps({'session': s.model_dump(mode='json'), \
'queue': [q.model_dump(mode='json') for q in e04.queue(s.questions)], 'blockers': blockers(s)}, indent=1) + '\n')"
```
