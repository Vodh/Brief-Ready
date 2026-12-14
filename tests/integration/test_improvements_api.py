"""Phase 7 API: readings, scenarios and conflict dismissal (FixtureProvider, no network)."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.orchestration.api.routes_analyze import RateLimiter, get_limiter, get_store
from backend.shared.llm.base import LLMChain, default_chain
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


def item(session: dict[str, Any], quote: str) -> dict[str, Any]:
    return next(r for r in session["requirements"] if r["quote"] == quote)


def test_readings_generate_choose_and_undo(client: TestClient, sid: str) -> None:
    session = client.get(f"/api/sessions/{sid}").json()
    rid = item(session, "place orders online")["id"]
    res = client.post(f"/api/sessions/{sid}/interpretations/{rid}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["decision_id"] is None  # generating readings decides nothing
    [interp] = body["session"]["interpretations"]
    assert interp["chosen_option_id"] is None and len(interp["options"]) >= 2
    again = client.post(f"/api/sessions/{sid}/interpretations/{rid}").json()
    assert again["session"]["interpretations"] == body["session"]["interpretations"]

    res = client.post(f"/api/sessions/{sid}/interpretations/{rid}/choose", json={"option_id": "A"})
    assert res.status_code == 200, res.text
    chosen = res.json()
    assert (
        chosen["decision_id"]
        and item(chosen["session"], "place orders online")["review_state"] == "approved"
    )
    assert len(chosen["session"]["questions"]) >= len(body["session"]["questions"])

    again = client.post(
        f"/api/sessions/{sid}/interpretations/{rid}/choose", json={"option_id": "B"}
    )
    assert again.status_code == 409
    undo = client.post(f"/api/sessions/{sid}/decisions/{chosen['decision_id']}/revert")
    assert undo.status_code == 200
    assert undo.json()["session"]["interpretations"][0]["chosen_option_id"] is None


def test_readings_refusals(client: TestClient, sid: str) -> None:
    session = client.get(f"/api/sessions/{sid}").json()
    missing = next(r["id"] for r in session["requirements"] if r["status"] == "missing")
    assert client.post(f"/api/sessions/{sid}/interpretations/{missing}").status_code == 409
    assert client.post(f"/api/sessions/{sid}/interpretations/REQ-999").status_code == 404
    assert client.post(f"/api/sessions/{sid}/interpretations/nope").status_code == 422
    assert client.post("/api/sessions/none/interpretations/REQ-001").status_code == 404


def test_readings_unavailable_is_503(client: TestClient) -> None:
    app.dependency_overrides[default_chain] = lambda: LLMChain([])
    res = client.post("/api/analyze", json={"text": SAMPLE_TEXT})
    app.dependency_overrides[default_chain] = fixture_chain
    sid = client.post("/api/analyze", json={"text": SAMPLE_TEXT}).json()["session_id"]
    assert res.status_code == 503
    app.dependency_overrides[default_chain] = lambda: LLMChain([])
    res = client.post(f"/api/sessions/{sid}/interpretations/REQ-002")
    assert res.status_code == 503 and "Nothing was added" in res.json()["detail"]
    assert client.get(f"/api/sessions/{sid}").json()["interpretations"] == []


def test_scenarios_offer_choose_and_lock(client: TestClient, sid: str) -> None:
    res = client.post(f"/api/sessions/{sid}/scenarios")
    assert res.status_code == 200, res.text
    scenarios = res.json()["session"]["scenarios"]
    cake = next(s for s in scenarios if s["bank_key"] == "last_item_two_customers")
    before = len(res.json()["session"]["questions"])
    res = client.post(
        f"/api/sessions/{sid}/scenarios/{cake['id']}/choose",
        json={"response_id": cake["responses"][0]["id"]},
    )
    assert res.status_code == 200, res.text
    s = res.json()["session"]
    assert len(s["questions"]) == before + 1
    assert any(e["item_id"] == cake["id"] for e in s["lock"]["must_implement"])
    brief = client.get(f"/api/sessions/{sid}/brief").json()
    assert cake["responses"][0]["rule"] in brief["markdown"]
    bad = client.post(
        f"/api/sessions/{sid}/scenarios/{cake['id']}/choose", json={"response_id": "zz"}
    )
    assert bad.status_code == 404


def test_dismiss_conflict(client: TestClient, sid: str) -> None:
    session = client.get(f"/api/sessions/{sid}").json()
    cid = session["conflicts"][0]["id"]
    res = client.post(f"/api/sessions/{sid}/conflicts/{cid}/dismiss", json={"note": "both ok"})
    assert res.status_code == 200, res.text
    assert res.json()["session"]["conflicts"][0]["resolved"]
    assert client.post(f"/api/sessions/{sid}/conflicts/{cid}/dismiss", json={}).status_code == 409
    assert client.post(f"/api/sessions/{sid}/conflicts/CNF-999/dismiss", json={}).status_code == 404


# --- what-if explorer and the follow-up loop (2026-12-12) ---------------------------------


def test_what_if_previews_every_option_without_recording(client: TestClient, sid: str) -> None:
    session = client.get(f"/api/sessions/{sid}").json()
    q = next(x for x in session["questions"] if x["type"] == "multiple_choice")
    res = client.get(f"/api/sessions/{sid}/questions/{q['id']}/what-if")
    assert res.status_code == 200, res.text
    body = res.json()
    assert [o["label"] for o in body["outcomes"]] == q["options"]
    assert all(o["summary"] for o in body["outcomes"])
    assert client.get(f"/api/sessions/{sid}").json()["decisions"] == session["decisions"]


def test_what_if_for_one_typed_answer(client: TestClient, sid: str) -> None:
    session = client.get(f"/api/sessions/{sid}").json()
    q = next(x for x in session["questions"] if x["state"] == "open")
    res = client.post(
        f"/api/sessions/{sid}/questions/{q['id']}/what-if",
        json={"value": "not sure", "custom": True},
    )
    assert res.status_code == 200, res.text
    assert res.json()["easier_follow_up"] is True
    assert (
        client.post(
            f"/api/sessions/{sid}/questions/{q['id']}/what-if", json={"not_decided": True}
        ).status_code
        == 422
    )


def test_vague_answer_returns_an_easier_follow_up(client: TestClient, sid: str) -> None:
    session = client.get(f"/api/sessions/{sid}").json()
    q = next(x for x in session["questions"] if x["state"] == "open")
    res = client.post(
        f"/api/sessions/{sid}/questions/{q['id']}/answer", json={"value": "idk", "custom": True}
    )
    assert res.status_code == 200, res.text
    follow = [x for x in res.json()["session"]["questions"] if x["parent_question_id"] == q["id"]]
    assert len(follow) == 1 and follow[0]["follow_up_round"] == 1
    assert follow[0]["state"] == "open"


def test_scenario_what_if(client: TestClient, sid: str) -> None:
    res = client.post(f"/api/sessions/{sid}/scenarios")
    assert res.status_code == 200, res.text
    scn = res.json()["session"]["scenarios"][0]
    w = client.get(f"/api/sessions/{sid}/scenarios/{scn['id']}/what-if")
    assert w.status_code == 200, w.text
    outcomes = w.json()["outcomes"]
    assert len(outcomes) == len(scn["responses"])
    assert all(o["must_implement"] for o in outcomes)  # each response becomes a rule
    assert client.get(f"/api/sessions/{sid}/scenarios/{scn['id']}/what-if").json() == w.json()
