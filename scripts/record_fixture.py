"""Record live LLM responses for one request as labelled fixtures (FixtureProvider format).

Usage (from the repo root):
    .venv/bin/python scripts/record_fixture.py REQUEST.txt OUT_DIR NAME [--provider gemini]

It runs the real pipeline on the request with ONE live provider (no fallback, so it never
records saved responses as if they were live), then writes the last response per task to
OUT_DIR/NAME_<task>.json. Review the result before committing it. Only synthetic requests.
"""

from __future__ import annotations

import argparse
import dataclasses
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.decision_engine import e05_parallel_reality as e05  # noqa: E402
from backend.decision_engine import e06_scenarios as e06  # noqa: E402
from backend.orchestration.state_machine import analyze  # noqa: E402
from backend.shared.config import settings  # noqa: E402
from backend.shared.llm.base import LLMChain, build_chain  # noqa: E402
from backend.shared.llm.fixture_provider import (  # noqa: E402
    FixtureProvider,
    RecordingProvider,
    save_recording,
)


def recording_chain(provider: str) -> tuple[LLMChain, RecordingProvider]:
    live = build_chain(dataclasses.replace(settings, llm_provider_order=[provider]))
    [inner] = live.providers
    if not inner.is_configured():
        raise SystemExit(f"{provider} is not configured (key/model missing in .env).")
    recorder = RecordingProvider(inner)
    return LLMChain([recorder], backoff_seconds=settings.llm_backoff_seconds), recorder


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("request", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("name")
    parser.add_argument("--provider", choices=["gemini", "groq"], default="gemini")
    parser.add_argument(
        "--improvements",
        action="store_true",
        help="record only scenario cards and readings (extract/questions come from OUT_DIR)",
    )
    args = parser.parse_args()

    text = args.request.read_text(encoding="utf-8")
    chain, recorder = recording_chain(args.provider)
    if args.improvements:
        # Rebuild the session from the saved extract/questions fixtures so REQ ids match them;
        # only the improvement tasks are recorded live.
        saved = LLMChain([FixtureProvider(args.out_dir)], backoff_seconds=0)
        session = analyze(text, saved, "record", settings.max_input_chars)
        session = e06.offer(chain, session)
        for r in session.requirements:
            if e05.can_interpret(r) is None:
                try:
                    session = e05.interpret(chain, session, r.id)
                except e05.ReadingsUnavailable as exc:
                    print(f"no readings for {r.id}: {exc}")
    else:
        session = analyze(text, chain, "record", settings.max_input_chars)
    label = (
        f"Saved demo response: live {recorder.name}/{recorder.model} output for "
        f"{args.request.name}, recorded {date.today().isoformat()}"
    )
    for path in save_recording(recorder, args.out_dir, args.name, label):
        print(f"wrote {path}")
    counts = {
        s: sum(r.status.value == s for r in session.requirements)
        for s in ("confirmed", "unclear", "missing")
    }
    print(f"items: {counts}, questions: {len(session.questions)}, notices: {session.notices}")
    if args.improvements:
        print(f"scenarios: {[s.title for s in session.scenarios]}")
        print(f"readings for: {[i.requirement_id for i in session.interpretations]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
