"""E09: Semantic Lock is a pure function of the registry."""

from typing import Any

from backend.decision_engine.e09_semantic_lock import build_lock
from backend.shared.models.requirement import RequirementRecord

TEXT = "a menu page"


def rec(
    rid: str, status: str = "confirmed", review: str = "pending", **kw: Any
) -> RequirementRecord:
    data: dict[str, Any] = {
        "id": rid,
        "text": rid,
        "category": "feature",
        "status": status,
        "source_type": "client_quote",
        "decision_area": "scope",
        "review_state": review,
    }
    if status != "missing":
        data.update(quote=TEXT, span=(0, len(TEXT)))
    else:
        data["source_type"] = "ai_suggestion"
    data.update(kw)
    return RequirementRecord(**data)


def ids(entries: list[Any]) -> list[str]:
    return [e.item_id for e in entries]


def test_lock_categories() -> None:
    lock = build_lock(
        [
            rec("REQ-001", review="approved"),
            rec("REQ-002"),  # confirmed but pending
            rec("REQ-003", review="rejected"),
            rec("REQ-004", status="unclear", review="approved"),
            rec("REQ-005", status="missing"),
            rec("REQ-006", review="deferred"),
        ]
    )
    assert ids(lock.must_implement) == ["REQ-001"]
    assert ids(lock.must_not_implement) == ["REQ-003"]
    assert ids(lock.must_not_decide_without_approval) == [
        "REQ-002",
        "REQ-004",
        "REQ-005",
        "REQ-006",
    ]


def test_lock_is_deterministic() -> None:
    records = [rec("REQ-001", review="approved"), rec("REQ-002", status="missing")]
    assert build_lock(records) == build_lock(records)


def test_every_item_lands_in_exactly_one_list() -> None:
    records = [rec(f"REQ-{i:03d}") for i in range(1, 6)]
    lock = build_lock(records)
    total = lock.must_implement + lock.must_not_implement + lock.must_not_decide_without_approval
    assert sorted(ids(total)) == [r.id for r in records]
