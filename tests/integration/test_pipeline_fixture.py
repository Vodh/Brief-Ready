"""Phase 3 gate: backend-only end-to-end run on the sample request using FixtureProvider.

The fixture holds real gemini-3.5-flash-lite output recorded on 2026-12-06 for
tests/mock_data/requests/sample_bakery.txt (a synthetic request).
"""

import pytest

from backend.orchestration.e10_brief_generator import TBC, render_brief
from backend.orchestration.state_machine import analyze
from backend.shared.models.enums import OrchestratorState, ReviewState, SourceType, Status
from backend.shared.models.session import ProjectSession
from tests.helpers import SAMPLE_TEXT, fixture_chain


@pytest.fixture(scope="module")
def session() -> ProjectSession:
    return analyze(SAMPLE_TEXT, fixture_chain(), "e2e", 5000)


def test_run_reaches_human_review_and_is_labelled_as_saved(session: ProjectSession) -> None:
    assert session.state is OrchestratorState.HUMAN_REVIEW
    assert session.used_saved_responses is True
    assert session.model_used == "fixture/saved-responses"
    assert session.original_text == SAMPLE_TEXT


def test_zero_unsupported_confirmed(session: ProjectSession) -> None:
    confirmed = [r for r in session.requirements if r.status is Status.CONFIRMED]
    assert confirmed
    for r in confirmed:
        assert r.source_type is SourceType.CLIENT_QUOTE and r.span and r.quote
        assert SAMPLE_TEXT[r.span[0] : r.span[1]] == r.quote


def test_missing_items_have_no_evidence(session: ProjectSession) -> None:
    missing = [r for r in session.requirements if r.status is Status.MISSING]
    assert missing and all(r.quote is None and r.span is None for r in missing)


def test_vague_and_hedged_wording_is_unclear(session: ProjectSession) -> None:
    by_text = {(r.quote or "").lower(): r for r in session.requirements}
    for fragment in ("modern", "maybe", "ideally"):
        matches = [r for q, r in by_text.items() if fragment in q]
        assert matches and all(r.status is Status.UNCLEAR for r in matches), fragment


def test_conflicting_dates_are_flagged(session: ProjectSession) -> None:
    assert len(session.conflicts) == 1
    flagged = [r for r in session.requirements if "conflict" in r.flags]
    assert len(flagged) == 2 and all(r.status is Status.UNCLEAR for r in flagged)


def test_item_count_is_reasonable(session: ProjectSession) -> None:
    assert 12 <= len(session.requirements) <= 22


def test_payment_model_is_asked_before_gateway(session: ProjectSession) -> None:
    ranked = [q for q in session.questions if q.priority is not None]
    keys = [q.decision_key for q in ranked]
    assert "payment_model" in keys and "gateway_selection" in keys
    assert keys.index("payment_model") < keys.index("gateway_selection")


def test_every_question_links_to_something_real(session: ProjectSession) -> None:
    ids = {r.id for r in session.requirements}
    for q in session.questions:
        assert set(q.linked_requirements) <= ids
        assert q.linked_requirements or q.decision_area


def test_nothing_is_locked_in_before_a_human_approves(session: ProjectSession) -> None:
    assert session.lock is not None
    assert session.lock.must_implement == []
    assert all(r.review_state is not ReviewState.APPROVED for r in session.requirements)


def test_brief_renders_with_to_be_confirmed(session: ProjectSession) -> None:
    brief = render_brief(session)
    assert "saved demo responses" in brief.markdown
    assert brief.data["fields"]["Budget & resources"] == TBC
    assert brief.data["checklist"] == []  # nothing approved yet
    assert SAMPLE_TEXT.splitlines()[0][:40] in brief.markdown
