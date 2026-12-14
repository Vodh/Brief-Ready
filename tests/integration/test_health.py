from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.shared.config import feedback_form_url
from backend.shared.llm.base import LLMChain, default_chain
from backend.shared.llm.fixture_provider import FixtureProvider


@pytest.fixture(autouse=True)
def _reset() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def test_health_with_no_provider_claims_none() -> None:
    app.dependency_overrides[default_chain] = lambda: LLMChain([])
    body = TestClient(app).get("/api/health").json()
    assert body["status"] == "ok"
    assert body["active_provider"] is None
    assert body["fixture_mode"] is False


def test_health_reports_fixture_mode(tmp_path: Path) -> None:
    app.dependency_overrides[default_chain] = lambda: LLMChain([FixtureProvider(tmp_path)])
    body = TestClient(app).get("/api/health").json()
    assert body["active_provider"] == "fixture"
    assert body["fixture_mode"] is True
    assert body["configured_providers"] == ["fixture"]


def test_health_reports_the_feedback_link(monkeypatch: pytest.MonkeyPatch) -> None:
    import backend.main as main
    from backend.shared.config import Settings

    app.dependency_overrides[default_chain] = lambda: LLMChain([])
    assert "feedback_url" in TestClient(app).get("/api/health").json()
    monkeypatch.setenv("FEEDBACK_FORM_URL", "https://forms.gle/abc123")
    monkeypatch.setattr(main, "settings", Settings())
    assert TestClient(app).get("/api/health").json()["feedback_url"] == "https://forms.gle/abc123"


@pytest.mark.parametrize(
    "value",
    [
        "https://forms.gle/abc123",
        "https://docs.google.com/forms/d/e/1FAIpQLSf_x/viewform",
        "  https://forms.gle/abc123  # team form",
    ],
)
def test_google_form_links_are_accepted(value: str) -> None:
    assert feedback_form_url(value.split("#")[0]) == value.split("#")[0].strip()


@pytest.mark.parametrize(
    "value",
    [
        "",
        "http://forms.gle/abc123",
        "https://forms.gle/",
        "https://docs.google.com/document/d/1/edit",
        "https://evil.example/forms/x",
        "https://forms.gle.evil.example/abc",
        "https://user:pw@forms.gle/abc",
        "javascript:alert(1)",
    ],
)
def test_other_links_are_refused(value: str) -> None:
    assert feedback_form_url(value) is None
