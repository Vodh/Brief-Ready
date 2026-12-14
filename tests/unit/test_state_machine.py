"""E11: deterministic orchestration, quote retry, failure handling."""

import pytest

from backend.orchestration.state_machine import (
    AnalysisUnavailable,
    InputRejected,
    analyze,
    blockers,
    check_input,
    next_state,
    normalise_for_analysis,
)
from backend.shared.llm.base import ProviderUnavailable
from backend.shared.models.enums import OrchestratorState, ReviewState, Status
from backend.shared.models.session import ProjectSession
from tests.helpers import cand, scripted_chain

TEXT = "We need a menu page and a contact form by March 3."
QUESTIONS = {"questions": [{"text": "What is the goal?", "type": "text", "decision_area": "goal"}]}


def test_input_checks() -> None:
    with pytest.raises(InputRejected):
        check_input("   ", 100)
    with pytest.raises(InputRejected):
        check_input("x" * 101, 100)
    check_input("ok", 100)


def test_analysis_copy_is_normalised_but_original_untouched() -> None:
    assert normalise_for_analysis("  “Hi”\n\n there ") == '"Hi" there'


def test_linear_transitions_then_review() -> None:
    s = ProjectSession(session_id="s", original_text="x", analysis_text="x")
    order = []
    for _ in range(5):
        s = s.model_copy(update={"state": next_state(s)})
        order.append(s.state)
    assert order == [
        OrchestratorState.EXTRACT,
        OrchestratorState.VALIDATE,
        OrchestratorState.REGISTER,
        OrchestratorState.CLARIFY,
        OrchestratorState.HUMAN_REVIEW,
    ]
    assert next_state(s) is OrchestratorState.LOCK  # nothing blocks an empty session


def test_full_run_stops_at_human_review_with_valid_evidence() -> None:
    chain, provider = scripted_chain(
        {
            "extract": {"requirements": [cand(quote="a menu page"), cand(quote="a contact form")]},
            "questions": QUESTIONS,
        }
    )
    s = analyze(TEXT, chain, "s1", 5000)
    assert s.state is OrchestratorState.HUMAN_REVIEW
    assert provider.tasks() == ["extract", "questions"]  # 1 extraction call + 1 question call
    for r in s.requirements:
        if r.span:
            assert TEXT[r.span[0] : r.span[1]] == r.quote
    assert s.lock is not None
    assert s.prompt_versions["extract"] == "extract_v1"
    assert s.model_used == "scripted/scripted-model"
    assert next_state(s) is OrchestratorState.HUMAN_REVIEW  # open high-priority work blocks LOCK


def test_fabricated_quote_fixed_on_retry() -> None:
    chain, provider = scripted_chain(
        {
            "extract": {"requirements": [cand(quote="a menu page with photos")]},
            "extract_quote_retry": {"requirements": [cand(quote="a menu page")]},
            "questions": QUESTIONS,
        }
    )
    s = analyze(TEXT, chain, "s1", 5000)
    assert "extract_quote_retry" in provider.tasks()
    assert any(r.quote == "a menu page" and r.status is Status.CONFIRMED for r in s.requirements)


def test_fabricated_quote_twice_becomes_review_needed_and_blocks_lock() -> None:
    bad = {"requirements": [cand(text="Online shop", quote="an online shop")]}
    chain, _ = scripted_chain({"extract": bad, "extract_quote_retry": bad, "questions": QUESTIONS})
    s = analyze(TEXT, chain, "s1", 5000)
    flagged = [r for r in s.requirements if r.review_state is ReviewState.REVIEW_NEEDED]
    assert len(flagged) == 1 and flagged[0].quote is None
    assert flagged[0].status is not Status.CONFIRMED
    assert any("need review" in b for b in blockers(s))


def test_dropped_on_retry_is_reported_in_notices() -> None:
    chain, _ = scripted_chain(
        {
            "extract": {"requirements": [cand(quote="an online shop")]},
            "extract_quote_retry": {"requirements": []},
            "questions": QUESTIONS,
        }
    )
    s = analyze(TEXT, chain, "s1", 5000)
    assert any("dropped" in n for n in s.notices)


def test_no_llm_means_no_analysis_not_fake_output() -> None:
    chain, _ = scripted_chain({"extract": ProviderUnavailable("down")})
    with pytest.raises(AnalysisUnavailable):
        analyze(TEXT, chain, "s1", 5000)


def test_question_step_failure_uses_templates_and_says_so() -> None:
    chain, _ = scripted_chain(
        {
            "extract": {"requirements": [cand(quote="a menu page")]},
            "questions": ProviderUnavailable("down"),
        }
    )
    s = analyze(TEXT, chain, "s1", 5000)
    assert s.questions and any("standard templates" in n for n in s.notices)
