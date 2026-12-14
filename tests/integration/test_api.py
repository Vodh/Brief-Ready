"""API-level tests with FixtureProvider (no network)."""

from collections.abc import Iterator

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


def test_analyze_then_get_session_and_brief(client: TestClient) -> None:
    res = client.post("/api/analyze", json={"text": SAMPLE_TEXT})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["state"] == "HUMAN_REVIEW" and body["used_saved_responses"] is True
    sid = body["session_id"]

    got = client.get(f"/api/sessions/{sid}")
    assert got.status_code == 200 and got.json()["original_text"] == SAMPLE_TEXT

    brief = client.get(f"/api/sessions/{sid}/brief")
    assert brief.status_code == 200
    assert "# Project brief (draft)" in brief.json()["markdown"]
    assert brief.json()["data"]["session_id"] == sid


def test_too_long_input_is_rejected(client: TestClient) -> None:
    res = client.post("/api/analyze", json={"text": "x" * 5001})
    assert res.status_code == 422


def test_empty_input_is_rejected(client: TestClient) -> None:
    assert client.post("/api/analyze", json={"text": ""}).status_code == 422
    assert client.post("/api/analyze", json={"text": "   "}).status_code == 422


def test_unknown_request_text_with_only_fixtures_is_503_not_fake(client: TestClient) -> None:
    res = client.post("/api/analyze", json={"text": "A request with no saved response."})
    assert res.status_code == 503
    assert "Nothing was generated" in res.json()["detail"]


def test_no_provider_at_all_is_503(client: TestClient) -> None:
    app.dependency_overrides[default_chain] = lambda: LLMChain([])
    assert client.post("/api/analyze", json={"text": SAMPLE_TEXT}).status_code == 503


def test_unknown_session_is_404(client: TestClient) -> None:
    assert client.get("/api/sessions/nope").status_code == 404
    assert client.get("/api/sessions/nope/brief").status_code == 404


def test_rate_limit(client: TestClient) -> None:
    limiter = RateLimiter(1)
    app.dependency_overrides[get_limiter] = lambda: limiter
    assert client.post("/api/analyze", json={"text": SAMPLE_TEXT}).status_code == 200
    assert client.post("/api/analyze", json={"text": SAMPLE_TEXT}).status_code == 429
