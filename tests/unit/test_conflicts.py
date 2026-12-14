"""Improvement 3: contradictions between an answer and the request are flagged, never guessed.

Dismissing a conflict is a reversible decision; nothing is ever deleted. (Switching an answer
and flagging dependents is tested in test_e07_decisions.py.)
"""

import pytest

from backend.decision_engine import e07_decisions as e07
from backend.orchestration.state_machine import analyze, blockers
from backend.shared.models.enums import DecisionAction, ReviewState
from backend.shared.models.session import ProjectSession
from tests.helpers import cand, scripted_chain

TEXT = "We sell cakes. Please add a Stripe checkout to the menu page. Customers can order online."
QUESTIONS = {
    "questions": [
        {
            "text": "How should customers pay?",
            "type": "multiple_choice",
            "decision_area": "functions_and_content",
            "decision_key": "payment_model",
        },
    ]
}


@pytest.fixture
def base() -> ProjectSession:
    chain, _ = scripted_chain(
        {
            "extract": {
                "requirements": [
                    cand(
                        quote="Stripe checkout",
                        category="feature",
                        decision_area="functions_and_content",
                    ),
                    cand(
                        quote="order online",
                        category="feature",
                        decision_area="functions_and_content",
                    ),
                ]
            },
            "questions": QUESTIONS,
        }
    )
    s = analyze(TEXT, chain, "s1", 5000)
    assert s.conflicts == []  # the request itself is consistent
    return s


def pay(s: ProjectSession) -> str:
    return next(q.id for q in s.questions if q.decision_key == "payment_model")


def stripe(s: ProjectSession) -> str:
    return next(r.id for r in s.requirements if r.quote == "Stripe checkout")


def test_answer_contradicting_request_opens_conflict(base: ProjectSession) -> None:
    s = e07.answer(base, pay(base), "In person").session
    [c] = [c for c in s.conflicts if not c.resolved]
    assert set(c.item_ids) == {pay(base), stripe(base)} and "checkout" in c.description
    r = next(r for r in s.requirements if r.id == stripe(base))
    assert "conflict" in r.flags
    assert any(c.id in b for b in blockers(s))  # the brief cannot be locked while it is open
    with pytest.raises(e07.NotAllowed):
        e07.decide(s, stripe(base), DecisionAction.APPROVE)


def test_consistent_answer_opens_nothing(base: ProjectSession) -> None:
    s = e07.answer(base, pay(base), "Online").session
    assert all(c.resolved for c in s.conflicts)


def test_changing_the_answer_resolves_it_without_deleting(base: ProjectSession) -> None:
    s = e07.answer(base, pay(base), "In person").session
    cid = s.conflicts[0].id
    s = e07.answer(s, pay(base), "Online").session
    c = next(c for c in s.conflicts if c.id == cid)
    assert c.resolved  # kept, marked resolved
    assert "conflict" not in next(r for r in s.requirements if r.id == stripe(base)).flags
    assert len(s.requirements) == len(base.requirements)
    assert len(s.questions) == len(base.questions)


def test_dismiss_is_recorded_and_reversible(base: ProjectSession) -> None:
    s = e07.answer(base, pay(base), "In person").session
    cid = s.conflicts[0].id
    out = e07.dismiss_conflict(s, cid, "Stripe is for gift cards only")
    c = next(c for c in out.session.conflicts if c.id == cid)
    assert c.resolved and c.resolution_decision_id == out.decision_id
    assert out.session.decisions[-1].target_id == cid
    with pytest.raises(e07.NotAllowed):
        e07.dismiss_conflict(out.session, cid)
    back = e07.revert(out.session, out.decision_id).session
    assert not next(c for c in back.conflicts if c.id == cid).resolved


def test_rejecting_the_contradicted_item_settles_it(base: ProjectSession) -> None:
    s = e07.answer(base, pay(base), "In person").session
    s = e07.decide(s, stripe(base), DecisionAction.REJECT).session
    assert all(c.resolved for c in s.conflicts)
    r = next(r for r in s.requirements if r.id == stripe(base))
    assert r.review_state is ReviewState.REJECTED  # rejected, still in the registry


def test_unknown_conflict(base: ProjectSession) -> None:
    with pytest.raises(e07.UnknownTarget):
        e07.dismiss_conflict(base, "CNF-999")
