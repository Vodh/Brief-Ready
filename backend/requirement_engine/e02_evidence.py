"""E02: Requirement DNA & evidence validator. Pure Python, never trusts the LLM.

- Finds each LLM quote in the ORIGINAL text and computes exact `start`/`end` offsets.
- Exact match first. If the quote occurs more than once, picks the occurrence nearest the LLM's
  offset. Case- and whitespace-tolerant matching is used ONLY to locate the span; the stored quote
  is always the exact original slice.
- A quote that cannot be found is rejected (the caller retries once, then marks it review_needed).
- Missing items never carry a quote, even if the LLM supplied one.
- Assigns stable IDs (REQ-001...). IDs are never reused within a session.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from backend.shared.models.enums import Status
from backend.shared.models.requirement import CandidateRequirement

# Quotation marks the LLM sometimes wraps around a quote. Stripping them only helps locate the span.
_OUTER_QUOTES = "\"'“”‘’`"
_ID_RE = re.compile(r"^([A-Z]+)-(\d+)$")


@dataclass(frozen=True)
class SpanMatch:
    quote: str  # exact original slice
    start: int
    end: int


@dataclass(frozen=True)
class ValidatedCandidate:
    candidate: CandidateRequirement
    span: SpanMatch | None  # None only for Missing items


@dataclass(frozen=True)
class RejectedCandidate:
    candidate: CandidateRequirement
    reason: str


@dataclass(frozen=True)
class EvidenceReport:
    accepted: list[ValidatedCandidate]
    rejected: list[RejectedCandidate]


def locate_quote(original: str, quote: str, hint_start: int | None = None) -> SpanMatch | None:
    """Return the span of `quote` in `original`, or None if it is not really there."""
    needle = quote.strip().strip(_OUTER_QUOTES).strip()
    if not needle:
        return None

    exact = [m.start() for m in re.finditer(re.escape(needle), original)]
    if exact:
        start = _nearest(exact, hint_start)
        return SpanMatch(original[start : start + len(needle)], start, start + len(needle))

    pattern = r"\s+".join(re.escape(token) for token in needle.split())
    loose = list(re.finditer(pattern, original, re.IGNORECASE))
    if loose:
        starts = [m.start() for m in loose]
        chosen = loose[starts.index(_nearest(starts, hint_start))]
        return SpanMatch(original[chosen.start() : chosen.end()], chosen.start(), chosen.end())
    return None


def _nearest(starts: list[int], hint: int | None) -> int:
    if hint is None:
        return starts[0]
    return min(starts, key=lambda s: (abs(s - hint), s))


def validate_candidates(
    original: str, candidates: Iterable[CandidateRequirement]
) -> EvidenceReport:
    accepted: list[ValidatedCandidate] = []
    rejected: list[RejectedCandidate] = []
    seen: set[tuple[int, int, str]] = set()

    for cand in candidates:
        if cand.proposed_status is Status.MISSING:
            # Rule 2: never keep evidence for a Missing item.
            accepted.append(ValidatedCandidate(cand.model_copy(update={"quote": None}), None))
            continue
        if not cand.quote or not cand.quote.strip():
            rejected.append(RejectedCandidate(cand, "no quote given for a stated requirement"))
            continue
        span = locate_quote(original, cand.quote, cand.start)
        if span is None:
            rejected.append(
                RejectedCandidate(cand, f"quote not found in the request: {cand.quote!r}")
            )
            continue
        key = (span.start, span.end, cand.text.strip().lower())
        if key in seen:
            continue  # exact duplicate from the LLM
        seen.add(key)
        accepted.append(ValidatedCandidate(cand, span))
    return EvidenceReport(accepted, rejected)


def next_id(prefix: str, existing: Iterable[str]) -> str:
    """Next stable ID like REQ-007: one more than the highest ever used (IDs are never reused)."""
    highest = 0
    for item in existing:
        match = _ID_RE.match(item)
        if match and match.group(1) == prefix:
            highest = max(highest, int(match.group(2)))
    return f"{prefix}-{highest + 1:03d}"
