"""Phase 4 API: decisions, answers, question changes and revert (FixtureProvider, no network)."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.orchestration.api.routes_analyze import RateLimiter, get_limiter, get_store
from backend.shared.llm.base import default_chain
from backend.shared.store.session_store import SessionStore
from tests.helpers import SAMPLE_TEXT, fixture_chain


@pytest.fixture
def client() -> Iterator[TestClient]:
    store = SessionStore()
    app.dependency_overrides[default_chain] = fixture_chain
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_limiter] = lambda: RateLimiter(100)
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def sid(client: TestClient) -> str:
    res = client.post("/api/analyze", json={"text": SAMPLE_TEXT})
    assert res.status_code == 200, res.text
    return str(res.json()["session_id"])


def by_id(items: list[dict[str, Any]], item_id: str) -> dict[str, Any]:
    return next(i for i in items if i["id"] == item_id)


def by_key(client: TestClient, sid: str, decision_key: str) -> dict[str, Any]:
    questions = client.get(f"/api/sessions/{sid}/questions").json()["questions"]
    return next(q for q in questions if q["decision_key"] == decision_key)


def next_q(client: TestClient, sid: str) -> str:
    return f"Q-{len(client.get(f'/api/sessions/{sid}').json()['questions']) + 1:03d}"


def test_get_questions_returns_short_ranked_queue(client: TestClient, sid: str) -> None:
    body = client.get(f"/api/sessions/{sid}/questions").json()
    top = body["queue"][0]
    assert len(body["queue"]) == 5 and top["decision_key"] == "payment_model"
    priorities = [q["priority"] for q in body["queue"]]
    assert priorities == sorted(priorities, reverse=True)
    assert any(top["id"] in b for b in body["blockers"])


def test_answer_pay_in_person_hides_gateway_and_reranks(client: TestClient, sid: str) -> None:
    pay, gateway = by_key(client, sid, "payment_model"), by_key(client, sid, "gateway_selection")
    res = client.post(
        f"/api/sessions/{sid}/questions/{pay['id']}/answer", json={"value": "In person"}
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["decision_id"] == "DEC-001"
    queue_ids = [q["id"] for q in body["queue"]]
    assert pay["id"] not in queue_ids and gateway["id"] not in queue_ids
    hidden = by_id(body["session"]["questions"], gateway["id"])
    assert hidden["state"] == "hidden" and hidden["hidden_reason"]
    item = by_id(body["session"]["requirements"], pay["linked_requirements"][0])
    assert item["status"] == "confirmed" and item["source_type"] == "client_answer"
    # the stored session is the new one
    stored = client.get(f"/api/sessions/{sid}").json()
    assert by_id(stored["questions"], gateway["id"])["state"] == "hidden"


def test_not_decided_yet(client: TestClient, sid: str) -> None:
    budget = by_key(client, sid, "budget")["id"]
    res = client.post(f"/api/sessions/{sid}/questions/{budget}/answer", json={"not_decided": True})
    assert res.status_code == 200
    assert by_id(res.json()["session"]["questions"], budget)["state"] == "deferred"


def test_decision_approve_reject_and_revert(client: TestClient, sid: str) -> None:
    url = f"/api/sessions/{sid}/decisions"
    ok = client.post(url, json={"action": "approve", "target_id": "REQ-005"})
    assert ok.status_code == 200
    assert by_id(ok.json()["session"]["requirements"], "REQ-005")["review_state"] == "approved"
    dec = ok.json()["decision_id"]
    back = client.post(f"{url}/{dec}/revert")
    assert back.status_code == 200
    assert by_id(back.json()["session"]["requirements"], "REQ-005")["review_state"] == "pending"
    assert back.json()["session"]["decisions"][-1]["reverts"] == dec


def test_edit_with_fabricated_quote_is_422_and_nothing_stored(client: TestClient, sid: str) -> None:
    before = client.get(f"/api/sessions/{sid}").json()
    res = client.post(
        f"/api/sessions/{sid}/decisions",
        json={"action": "edit", "target_id": "REQ-015", "changes": {"quote": "budget is $5k"}},
    )
    assert res.status_code == 422 and "not in the original request" in res.json()["detail"]
    assert client.get(f"/api/sessions/{sid}").json() == before


def test_refusals_map_to_409_and_404(client: TestClient, sid: str) -> None:
    url = f"/api/sessions/{sid}/decisions"
    no_evidence = client.post(url, json={"action": "approve", "target_id": "REQ-015"})
    assert no_evidence.status_code == 409
    assert client.post(url, json={"action": "approve", "target_id": "REQ-999"}).status_code == 404
    approve = {"action": "approve", "target_id": "REQ-001"}
    assert client.post("/api/sessions/nope/decisions", json=approve).status_code == 404
    assert client.post(url, json={"action": "answer", "target_id": "REQ-001"}).status_code == 422
    assert client.post(url, json={"action": "edit", "target_id": "REQ-001"}).status_code == 422
    assert client.get("/api/sessions/nope/questions").status_code == 404


def test_question_ops(client: TestClient, sid: str) -> None:
    url, new_id = f"/api/sessions/{sid}/questions", next_q(client, sid)
    added = client.post(
        url,
        json={
            "op": "add",
            "question": {"text": "Gluten-free labels?", "type": "yes_no", "decision_area": "scope"},
        },
    )
    assert added.status_code == 200, added.text
    new = by_id(added.json()["session"]["questions"], new_id)
    assert new["source_type"] == "user_edit"

    edited = client.post(
        url, json={"op": "edit", "question_id": new_id, "changes": {"text": "GF labels?"}}
    )
    assert by_id(edited.json()["session"]["questions"], new_id)["text"] == "GF labels?"
    deferred = client.post(url, json={"op": "defer", "question_id": new_id})
    assert by_id(deferred.json()["session"]["questions"], new_id)["state"] == "deferred"
    removed = client.post(url, json={"op": "remove", "question_id": new_id})
    assert by_id(removed.json()["session"]["questions"], new_id)["state"] == "removed"
    assert client.post(url, json={"op": "remove"}).status_code == 422
    assert client.post(url, json={"op": "add"}).status_code == 422


def test_brief_reflects_answers(client: TestClient, sid: str) -> None:
    launch = by_key(client, sid, "launch_date")["id"]
    client.post(f"/api/sessions/{sid}/questions/{launch}/answer", json={"value": "March 10"})
    md = client.get(f"/api/sessions/{sid}/brief").json()["markdown"]
    assert "Client answer" in md and "March 10" in md
