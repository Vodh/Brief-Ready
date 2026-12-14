"""E04: P(q) = max(1, D) * I * R / E, short queue, hide-not-delete.

Done when: answering "pay at pickup" removes gateway and online-refund questions
and re-ranks the rest.
"""

from typing import Any

from backend.decision_engine.e08_dependencies import dependents, irrelevant_after
from backend.requirement_engine.e04_ranking import (
    hide_irrelevant,
    priority,
    queue,
    rank,
    with_dependents,
)
from backend.shared.models.enums import QuestionState
from backend.shared.models.question import Question


def q(qid: str, **kw: Any) -> Question:
    data: dict[str, Any] = {
        "id": qid,
        "text": f"Question {qid}?",
        "type": "text",
        "decision_area": "scope",
    }
    data.update(kw)
    return Question(**data)


def test_formula() -> None:
    assert priority(q("Q-001", impact=5, risk=4, effort=2, dependents_count=3)) == 30.0
    assert priority(q("Q-002", impact=5, risk=4, effort=2, dependents_count=0)) == 10.0  # max(1, D)


def test_rank_is_descending_with_stable_ties() -> None:
    ranked = rank([q("Q-002"), q("Q-001"), q("Q-003", impact=5)])
    assert [x.id for x in ranked] == ["Q-003", "Q-001", "Q-002"]
    assert all(x.priority is not None for x in ranked)


def test_queue_is_short_open_first_then_deferred() -> None:
    qs = [q(f"Q-{i:03d}") for i in range(1, 8)]
    qs[0] = q("Q-001", impact=5, state="deferred")
    qs[1] = q("Q-002", state="answered", answer={"value": "x"})
    qs[2] = q("Q-003", state="hidden", hidden_reason="r")
    out = queue(qs)
    assert len(out) == 5
    assert "Q-002" not in [x.id for x in out] and "Q-003" not in [x.id for x in out]
    assert queue(qs, size=10)[-1].id == "Q-001"  # deferred stays open, after open ones


def test_pay_at_pickup_hides_gateway_and_refund_questions_and_reranks() -> None:
    qs = with_dependents(
        [
            q("Q-001", text="How will customers pay?", decision_key="payment_model"),
            q("Q-002", text="Which gateway?", decision_key="gateway_selection", impact=5),
            q("Q-003", text="Online refund policy?", decision_key="digital_refund_policy"),
            q("Q-004", text="Launch date?", decision_key="launch_date"),
            q("Q-005", text="How does pickup work?", decision_key="pickup_process"),
        ],
        dependents,
    )
    assert next(x for x in qs if x.id == "Q-001").dependents_count >= 5
    before = [x.id for x in queue(qs)]
    assert before[0] == "Q-001"  # most dependents -> asked first

    gone = irrelevant_after("payment_model", "In person")
    after = hide_irrelevant(qs, gone, "Customers pay in person, so this no longer applies.")
    hidden = {x.id: x for x in after if x.state is QuestionState.HIDDEN}
    assert set(hidden) == {"Q-002", "Q-003"}
    assert all(x.hidden_reason for x in hidden.values())
    assert len(after) == len(qs)  # nothing deleted
    remaining = [x.id for x in queue(after)]
    assert "Q-002" not in remaining and "Q-005" in remaining
