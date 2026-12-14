"""E02: evidence validator. Done when: fabricated quotes are rejected 100% of the time and valid
quotes match exactly 100% of the time."""

import pytest

from backend.requirement_engine.e02_evidence import locate_quote, next_id, validate_candidates
from backend.shared.models.enums import Status
from backend.shared.models.requirement import CandidateRequirement
from tests.helpers import SAMPLE_TEXT, cand

TEXT = "We need a menu page. Then a MENU   page\nfor drinks. Deadline: March 3."


def c(**kw: object) -> CandidateRequirement:
    return CandidateRequirement.model_validate(cand(**kw))


def test_exact_quote_gets_correct_offsets_even_if_llm_offsets_are_wrong() -> None:
    span = locate_quote(TEXT, "Deadline: March 3", hint_start=0)
    assert span is not None
    assert TEXT[span.start : span.end] == span.quote == "Deadline: March 3"


def test_repeated_quote_picks_occurrence_nearest_llm_offset() -> None:
    text = "pay online. ... pay online."
    second = text.rindex("pay online")
    assert locate_quote(text, "pay online", hint_start=second - 2).start == second  # type: ignore[union-attr]
    assert locate_quote(text, "pay online", hint_start=None).start == 0  # type: ignore[union-attr]


def test_case_and_whitespace_tolerance_stores_the_exact_original_slice() -> None:
    span = locate_quote(TEXT, "menu page for drinks")
    assert span is not None
    assert span.quote == "MENU   page\nfor drinks"
    assert TEXT[span.start : span.end] == span.quote


def test_outer_quotation_marks_are_ignored_when_locating() -> None:
    span = locate_quote(TEXT, "“a menu page”")
    assert span is not None and span.quote == "a menu page"


@pytest.mark.parametrize(
    "fabricated",
    [
        "We need a cafe menu",  # changed word
        "menu page with prices",  # invented detail
        "We need a menu page for drinks",  # two separate fragments joined
        "Deadline: March 4",  # changed date
        "a website",  # not in text at all
        "   ",  # empty
    ],
)
def test_fabricated_quotes_are_always_rejected(fabricated: str) -> None:
    assert locate_quote(TEXT, fabricated) is None
    report = validate_candidates(TEXT, [c(quote=fabricated)])
    assert report.accepted == [] and len(report.rejected) == 1


def test_every_valid_quote_from_the_saved_llm_output_matches_exactly() -> None:
    import json

    from tests.helpers import LLM_RESPONSES

    raw = json.loads((LLM_RESPONSES / "sample_bakery_extract.json").read_text())
    cands = [CandidateRequirement.model_validate(x) for x in raw["response"]["requirements"]]
    report = validate_candidates(SAMPLE_TEXT, cands)
    assert report.rejected == []
    for item in report.accepted:
        if item.span:
            assert SAMPLE_TEXT[item.span.start : item.span.end] == item.span.quote


def test_missing_items_lose_any_quote_the_llm_gave() -> None:
    report = validate_candidates(TEXT, [c(proposed_status="missing", quote="menu page")])
    assert report.accepted[0].span is None
    assert report.accepted[0].candidate.quote is None
    assert report.accepted[0].candidate.proposed_status is Status.MISSING


def test_stated_item_without_quote_is_rejected() -> None:
    assert len(validate_candidates(TEXT, [c(quote=None)]).rejected) == 1


def test_exact_duplicates_are_dropped() -> None:
    report = validate_candidates(TEXT, [c(quote="a menu page"), c(quote="a menu page")])
    assert len(report.accepted) == 1


def test_ids_are_stable_and_never_reused() -> None:
    assert next_id("REQ", []) == "REQ-001"
    assert next_id("REQ", ["REQ-001", "REQ-007", "Q-020"]) == "REQ-008"
    assert next_id("Q", ["REQ-001", "Q-009"]) == "Q-010"
