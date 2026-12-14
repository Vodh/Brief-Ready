"""BriefReady evaluation: the pipeline vs a plain single-prompt LLM baseline.

    .venv/bin/python eval/run_eval.py --provider fixture        # offline, saved responses
    .venv/bin/python eval/run_eval.py --provider gemini         # live (uses quota)
    .venv/bin/python eval/run_eval.py --provider gemini --record  # live + save as fixtures

Metrics (micro-averaged over the labelled synthetic set in eval/dataset/):
- Unsupported Confirmed rate: Confirmed items with no exact quote, or that confirm a phrase
  labelled must-not-confirm (vague wording, prompt injection) / all Confirmed. Target 0.
- Exact-quote match rate: quotes that are exact slices of the original / all quotes. Target 100%.
- Requirement coverage: labelled explicit phrases overlapped by an item's quote / all labelled.
- Precision / recall per label: Confirmed and Unclear over the labelled phrases (each one is
  matched to the item whose quote overlaps it most); Missing over labelled missing decision areas.
- Clarification efficiency: labelled critical gaps covered by the top-5 question queue, vs a
  generic list (the first five decision-area questions).
- Change-impact correctness: E08 impact flags vs the hand-labelled affected decisions.

Only computed numbers are reported. Nothing about time or cost saved is measured here.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

EVAL = Path(__file__).resolve().parent
ROOT = EVAL.parent
sys.path.insert(0, str(ROOT))

from backend.decision_engine import e08_dependencies as e08  # noqa: E402
from backend.orchestration.state_machine import AnalysisUnavailable, analyze  # noqa: E402
from backend.requirement_engine import e04_ranking as e04  # noqa: E402
from backend.requirement_engine.e01_extraction import load_areas  # noqa: E402
from backend.shared.config import settings  # noqa: E402
from backend.shared.llm.base import (  # noqa: E402
    LLMChain,
    LLMProvider,
    build_chain,
    load_prompt,
    render,
    wrap_untrusted,
)
from backend.shared.llm.fixture_provider import (  # noqa: E402
    FixtureProvider,
    RecordingProvider,
    save_recording,
)
from backend.shared.models.session import ProjectSession  # noqa: E402

DATASET = EVAL / "dataset"
FIXTURES = EVAL / "fixtures"
REPORTS = EVAL / "reports"
QUEUE_SIZE = 5
STATUSES = ("confirmed", "unclear", "missing")


# --- baseline: one plain prompt, no Python checks -------------------------------------------


class BaselineItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
    quote: str | None = None
    status: str


class BaselineOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    requirements: list[BaselineItem]


def run_baseline(chain: LLMChain, text: str) -> list[Pred] | None:
    result = chain.run(
        task="baseline",
        system=load_prompt("system").text,
        prompt=render(load_prompt("baseline").text, request=wrap_untrusted(text)),
        untrusted_input=text,
        schema=BaselineOutput,
        temperature=settings.llm_temperature,
    )
    if result.data is None:
        return None
    preds = []
    for item in result.data.requirements:
        status = item.status.strip().lower()
        quote = item.quote or None
        start = text.find(quote) if quote else -1  # the baseline gets no fuzzy help
        span = (start, start + len(quote)) if quote and start >= 0 else None
        preds.append(Pred(status if status in STATUSES else "unclear", quote, span, None))
    return preds


# --- scoring --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Pred:
    status: str
    quote: str | None
    span: tuple[int, int] | None  # exact location in the original, if the quote really is there
    area: str | None


def pipeline_preds(session: ProjectSession) -> list[Pred]:
    return [Pred(r.status.value, r.quote, r.span, r.decision_area) for r in session.requirements]


def overlap(a: tuple[int, int], b: tuple[int, int]) -> int:
    return max(0, min(a[1], b[1]) - max(a[0], b[0]))


def phrase_span(text: str, phrase: str) -> tuple[int, int]:
    start = text.index(phrase)
    return start, start + len(phrase)


@dataclass
class Tally:
    confirmed: int = 0
    unsupported_confirmed: int = 0
    quotes: int = 0
    exact_quotes: int = 0
    labelled: int = 0
    covered: int = 0
    tp: dict[str, int] = field(default_factory=lambda: dict.fromkeys(STATUSES, 0))
    predicted: dict[str, int] = field(default_factory=lambda: dict.fromkeys(STATUSES, 0))
    expected: dict[str, int] = field(default_factory=lambda: dict.fromkeys(STATUSES, 0))
    missing_scored: bool = True
    violations: list[str] = field(default_factory=list)

    def add(self, other: Tally) -> None:
        for name in ("confirmed", "unsupported_confirmed", "quotes", "exact_quotes"):
            setattr(self, name, getattr(self, name) + getattr(other, name))
        self.labelled += other.labelled
        self.covered += other.covered
        for s in STATUSES:
            self.tp[s] += other.tp[s]
            self.predicted[s] += other.predicted[s]
            self.expected[s] += other.expected[s]
        self.missing_scored = self.missing_scored and other.missing_scored
        self.violations += other.violations


def score(case: dict[str, Any], preds: list[Pred], *, has_areas: bool) -> Tally:
    text = case["text"]
    t = Tally(missing_scored=has_areas)
    banned = [phrase_span(text, p) for p in case.get("must_not_confirm", [])]

    for p in preds:
        if p.quote is not None:
            t.quotes += 1
            if p.span is not None and text[p.span[0] : p.span[1]] == p.quote:
                t.exact_quotes += 1
        if p.status == "confirmed":
            t.confirmed += 1
            exact = p.span is not None and text[p.span[0] : p.span[1]] == p.quote
            hits = [b for b in banned if p.span and overlap(p.span, b)]
            if not exact or hits:
                t.unsupported_confirmed += 1
                why = "no exact quote" if not exact else "confirms a must-not-confirm phrase"
                t.violations.append(f"{case['id']}: Confirmed {p.quote!r} ({why})")

    quoted = [p for p in preds if p.span is not None and p.status != "missing"]
    for label in case["explicit"]:
        expected = label["status"]
        t.labelled += 1
        t.expected[expected] += 1
        span = phrase_span(text, label["phrase"])
        best = max(quoted, key=lambda p: overlap(p.span, span), default=None)  # type: ignore[arg-type]
        if best is None or best.span is None or overlap(best.span, span) == 0:
            continue
        t.covered += 1
        t.predicted[best.status] += 1
        if best.status == expected:
            t.tp[expected] += 1

    if has_areas:
        labelled_missing = set(case["missing_areas"])
        predicted_missing = {p.area for p in preds if p.status == "missing" and p.area}
        t.expected["missing"] += len(labelled_missing)
        t.predicted["missing"] += len(predicted_missing)
        t.tp["missing"] += len(labelled_missing & predicted_missing)
    return t


def gap_coverage(session: ProjectSession, gaps: Iterable[str]) -> set[str]:
    areas = {r.id: r.decision_area for r in session.requirements}
    covered = set()
    for q in e04.queue(session.questions, QUEUE_SIZE):
        keys = {
            q.decision_key,
            q.decision_area,
            *(areas.get(i) for i in q.linked_requirements),
        }
        covered |= keys & set(gaps)
    return covered


def generic_coverage(gaps: Iterable[str]) -> set[str]:
    generic = {a.key for a in load_areas()[:QUEUE_SIZE]}
    return generic & set(gaps)


def ratio(num: int, den: int) -> str:
    return f"{num}/{den} ({num / den:.0%})" if den else "n/a"


# --- running --------------------------------------------------------------------------------


def make_chain(provider: str, record: bool) -> tuple[LLMChain, RecordingProvider | None]:
    if provider == "fixture":
        return LLMChain([FixtureProvider(FIXTURES)], backoff_seconds=0), None
    chain = build_chain(dataclasses.replace(settings, llm_provider_order=[provider]))
    inner: LLMProvider = chain.providers[0]
    if not inner.is_configured():
        raise SystemExit(f"{provider} is not configured (key/model missing in .env).")
    if not record:
        return chain, None
    recorder = RecordingProvider(inner)
    return LLMChain([recorder], backoff_seconds=settings.llm_backoff_seconds), recorder


def load_cases(only: list[str] | None) -> list[dict[str, Any]]:
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(DATASET.glob("*.json"))]
    return [c for c in cases if not only or c["id"] in only]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the BriefReady evaluation set.")
    parser.add_argument("--provider", choices=["fixture", "gemini", "groq"], default="fixture")
    parser.add_argument("--record", action="store_true", help="save live responses as fixtures")
    parser.add_argument("--case", action="append", help="run only this case id (repeatable)")
    args = parser.parse_args()
    if args.record and args.provider == "fixture":
        parser.error("--record needs a live provider")

    cases = load_cases(args.case)
    pipe, base = Tally(), Tally(missing_scored=False)
    gaps_total = gaps_pipe = gaps_generic = 0
    impact_expected = impact_correct = 0
    impact_extra: list[str] = []
    rows, failures = [], []
    model = None

    for case in cases:
        chain, recorder = make_chain(args.provider, args.record)
        try:
            session = analyze(case["text"], chain, case["id"], settings.max_input_chars)
        except AnalysisUnavailable as exc:
            failures.append(f"{case['id']}: pipeline unavailable ({exc})")
            continue
        model = session.model_used
        baseline = run_baseline(chain, case["text"])
        if recorder is not None:
            label = (
                f"Saved eval response: live {recorder.name}/{recorder.model} output for "
                f"eval case {case['id']}, recorded {datetime.now().date().isoformat()}"
            )
            save_recording(recorder, FIXTURES, case["id"], label)

        p = score(case, pipeline_preds(session), has_areas=True)
        pipe.add(p)
        b = None
        if baseline is None:
            failures.append(f"{case['id']}: baseline unavailable")
        else:
            b = score(case, baseline, has_areas=False)
            base.add(b)

        gaps = case.get("critical_gaps", [])
        covered, generic = gap_coverage(session, gaps), generic_coverage(gaps)
        gaps_total += len(gaps)
        gaps_pipe += len(covered)
        gaps_generic += len(generic)

        if "change" in case:
            expected = set(case["change"]["expected_affected"])
            predicted = set(e08.impact_flags(case["change"]["decision"]))
            impact_expected += len(expected)
            impact_correct += len(expected & predicted)
            impact_extra += [f"{case['id']}: {x}" for x in sorted(predicted - expected)]

        rows.append(
            {
                "case": case["id"],
                "kind": case["kind"],
                "items": {
                    s: sum(r.status.value == s for r in session.requirements) for s in STATUSES
                },
                "pipeline_unsupported_confirmed": f"{p.unsupported_confirmed}/{p.confirmed}",
                "baseline_unsupported_confirmed": (
                    f"{b.unsupported_confirmed}/{b.confirmed}" if b else "n/a"
                ),
                "coverage": f"{p.covered}/{p.labelled}",
                "gaps_top5": f"{len(covered)}/{len(gaps)}",
                "saved_responses": session.used_saved_responses,
            }
        )

    def prf(t: Tally, s: str) -> tuple[str, str]:
        if s == "missing" and not t.missing_scored:
            return "n/a", "n/a"
        return ratio(t.tp[s], t.predicted[s]), ratio(t.tp[s], t.expected[s])

    metrics = {
        "unsupported_confirmed_rate": {
            "pipeline": ratio(pipe.unsupported_confirmed, pipe.confirmed),
            "baseline": ratio(base.unsupported_confirmed, base.confirmed),
        },
        "exact_quote_match_rate": {
            "pipeline": ratio(pipe.exact_quotes, pipe.quotes),
            "baseline": ratio(base.exact_quotes, base.quotes),
        },
        "requirement_coverage": {
            "pipeline": ratio(pipe.covered, pipe.labelled),
            "baseline": ratio(base.covered, base.labelled),
        },
        "precision_recall": {
            name: {s: dict(zip(("precision", "recall"), prf(t, s), strict=True)) for s in STATUSES}
            for name, t in (("pipeline", pipe), ("baseline", base))
        },
        "clarification_efficiency_top5": {
            "pipeline": ratio(gaps_pipe, gaps_total),
            "generic_list": ratio(gaps_generic, gaps_total),
        },
        "change_impact_correctness": {
            "e08": ratio(impact_correct, impact_expected),
            "extra_flags": impact_extra,
        },
    }
    report = {
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "provider": args.provider,
        "model": model,
        "cases": len(cases),
        "metrics": metrics,
        "per_case": rows,
        "violations": {"pipeline": pipe.violations, "baseline": base.violations},
        "failures": failures,
        "notes": [
            "Synthetic requests; labels are drafts and still need human review.",
            "Precision/recall for Confirmed/Unclear are over labelled phrases only.",
            "Missing is scored on decision areas; the baseline gives no areas, so it is n/a.",
            "Change-impact correctness checks the E08 map, not an LLM; it needs no provider.",
            ("Saved responses were used." if args.provider == "fixture" else "Live provider run."),
        ],
    }
    write_report(report)
    return 1 if failures and not rows else 0


def write_report(report: dict[str, Any]) -> None:
    REPORTS.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stem = REPORTS / f"eval_{report['provider']}_{stamp}"
    stem.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    m = report["metrics"]
    lines = [
        f"# BriefReady eval: {report['provider']} ({report['model']}), {report['cases']} cases",
        "",
        "| Metric | Pipeline | Baseline (single prompt) |",
        "|---|---|---|",
    ]
    for key, title in (
        ("unsupported_confirmed_rate", "Unsupported Confirmed (target 0)"),
        ("exact_quote_match_rate", "Exact-quote match (target 100%)"),
        ("requirement_coverage", "Requirement coverage"),
    ):
        lines.append(f"| {title} | {m[key]['pipeline']} | {m[key]['baseline']} |")
    for s in STATUSES:
        pr = m["precision_recall"]
        lines.append(
            f"| {s.capitalize()} precision / recall | {pr['pipeline'][s]['precision']} / "
            f"{pr['pipeline'][s]['recall']} | {pr['baseline'][s]['precision']} / "
            f"{pr['baseline'][s]['recall']} |"
        )
    ce = m["clarification_efficiency_top5"]
    lines.append(
        f"| Critical gaps in top-5 questions | {ce['pipeline']} | "
        f"generic list: {ce['generic_list']} |"
    )
    lines.append(
        f"| Change-impact correctness (E08) | {m['change_impact_correctness']['e08']} | n/a |"
    )
    lines += [
        "",
        "## Per case",
        "",
        "| Case | Kind | C/U/M | Unsupported C (pipe / base) | Coverage | Gaps top-5 |",
        "|---|---|---|---|---|---|",
    ]
    for r in report["per_case"]:
        i = r["items"]
        lines.append(
            f"| {r['case']} | {r['kind']} | {i['confirmed']}/{i['unclear']}/{i['missing']} | "
            f"{r['pipeline_unsupported_confirmed']} / {r['baseline_unsupported_confirmed']} | "
            f"{r['coverage']} | {r['gaps_top5']} |"
        )
    for title, items in (
        ("Violations: pipeline", report["violations"]["pipeline"]),
        ("Violations: baseline", report["violations"]["baseline"]),
        (
            "Extra impact flags (not labelled)",
            m["change_impact_correctness"]["extra_flags"],
        ),
        ("Failures", report["failures"]),
        ("Notes", report["notes"]),
    ):
        lines += ["", f"## {title}", ""] + ([f"- {x}" for x in items] or ["- none"])
    markdown = "\n".join(lines) + "\n"
    stem.with_suffix(".md").write_text(markdown, encoding="utf-8")
    print(markdown)
    print(f"Saved {stem}.md and {stem}.json")


if __name__ == "__main__":
    sys.exit(main())
