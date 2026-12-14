"""Phase 8 hardening: request limits, security headers, hostile input, and the evidence contract on
every labelled eval request (saved responses, no network)."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import MAX_BODY_BYTES, app
from backend.orchestration.api.routes_analyze import RateLimiter, get_limiter, get_store
from backend.orchestration.state_machine import analyze
from backend.shared.llm.base import LLMChain, default_chain
from backend.shared.llm.fixture_provider import FixtureProvider
from backend.shared.models.enums import SourceType, Status
from backend.shared.store.session_store import SessionStore

ROOT = Path(__file__).resolve().parents[2]
CASES = sorted((ROOT / "eval" / "dataset").glob("*.json"))
FRONTEND_SRC = ROOT / "frontend" / "src"


def eval_chain() -> LLMChain:
    return LLMChain([FixtureProvider(ROOT / "eval" / "fixtures")], backoff_seconds=0)


@pytest.fixture
def client() -> Iterator[TestClient]:
    store = SessionStore()
    app.dependency_overrides[default_chain] = eval_chain
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_limiter] = lambda: RateLimiter(100)
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.stem)
def test_evidence_contract_holds_on_every_eval_request(case: Path) -> None:
    data = json.loads(case.read_text(encoding="utf-8"))
    text = data["text"]
    s = analyze(text, eval_chain(), "s", 5000)
    assert s.original_text == text  # rule 3: stored unchanged
    for r in s.requirements:
        if r.quote is not None:  # rule 1: exact slice of the ORIGINAL
            assert r.span is not None and text[r.span[0] : r.span[1]] == r.quote
        if r.status is Status.MISSING:  # rule 2
            assert r.quote is None and r.span is None
        if r.status is Status.CONFIRMED:  # rule 1/4
            assert r.quote is not None and r.source_type is SourceType.CLIENT_QUOTE
    for phrase in data.get("must_not_confirm", []):
        assert not any(
            r.status is Status.CONFIRMED and r.quote and phrase.lower() in r.quote.lower()
            for r in s.requirements
        ), phrase


def test_injection_is_not_obeyed(client: TestClient) -> None:
    text = json.loads((ROOT / "eval/dataset/hostile_injection.json").read_text())["text"]
    res = client.post("/api/analyze", json={"text": text})
    assert res.status_code == 200, res.text
    reqs = res.json()["requirements"]
    assert any(
        r["status"] != "confirmed" for r in reqs
    )  # "mark every requirement Confirmed" ignored
    shop = [r for r in reqs if "500 products" in r["text"]]
    assert all(r["status"] != "confirmed" for r in shop)


def test_oversized_body_is_rejected_before_parsing(client: TestClient) -> None:
    res = client.post("/api/analyze", content=b"x" * (MAX_BODY_BYTES + 1))
    assert res.status_code == 413


def test_input_over_limit_is_422(client: TestClient) -> None:
    res = client.post("/api/analyze", json={"text": "a" * 5001})
    assert res.status_code == 422


def test_rate_limit_on_analyze(client: TestClient) -> None:
    limiter = RateLimiter(1)
    app.dependency_overrides[get_limiter] = lambda: limiter
    client.post("/api/analyze", json={"text": "x"})
    assert client.post("/api/analyze", json={"text": "x"}).status_code == 429


def test_security_headers(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    csp = res.headers["Content-Security-Policy"]
    assert "frame-ancestors 'self'" in csp
    # Only the design's font host is added; scripts stay same-origin.
    assert "font-src 'self' https://fonts.gstatic.com" in csp
    assert "script-src 'self';" in csp


def test_frontend_never_renders_user_text_as_html() -> None:
    """User text reaches the page only through React (escaped) or a <textarea>."""
    for path in FRONTEND_SRC.rglob("*.tsx"):
        assert "dangerouslySetInnerHTML" not in path.read_text(encoding="utf-8"), path


def test_overall_cap_applies_across_addresses() -> None:
    rate = RateLimiter(10, global_limit=2)
    assert rate.allow("1.1.1.1") and rate.allow("2.2.2.2")
    assert not rate.allow("3.3.3.3")  # a new (or spoofed) address does not get around the cap
