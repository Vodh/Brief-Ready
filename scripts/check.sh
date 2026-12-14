#!/usr/bin/env bash
# Lint, type-check and test everything. Exits non-zero on the first failure.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND="$ROOT/frontend"
# Node may be installed per-user (no sudo) in ~/.local/node; use it when it is not on PATH.
if ! command -v npm >/dev/null 2>&1 && [[ -x "$HOME/.local/node/bin/npm" ]]; then
  export PATH="$HOME/.local/node/bin:$PATH"
fi
BIN="$ROOT/.venv/bin"

if [[ ! -x "$BIN/pytest" ]]; then
  echo "Python venv missing. From the project root run:"
  echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt"
  exit 1
fi

cd "$ROOT"
echo "== ruff ==";   "$BIN/ruff" check backend tests eval scripts
echo "== black ==";  "$BIN/black" --check --quiet backend tests eval scripts
echo "== mypy ==";   "$BIN/mypy" backend
echo "== pytest =="; "$BIN/pytest" -q

if [[ -f "$FRONTEND/package.json" ]] && command -v npm >/dev/null 2>&1; then
  cd "$FRONTEND"
  echo "== frontend =="
  [[ -d node_modules ]] || npm install
  npm run lint && npm run typecheck && npm run test
  if [[ -d "$HOME/Library/Caches/ms-playwright" || -d "$HOME/.cache/ms-playwright" ]]; then
    echo "== e2e =="; npm run e2e
  else
    echo "[check] e2e skipped: run 'npx playwright install chromium' in frontend/ to enable it."
  fi
else
  echo "[check] Frontend skipped: not set up yet (no package.json) or npm not installed."
fi

echo "All checks passed."
