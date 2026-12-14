"""Settings loaded from environment variables (.env at the project root). Keys stay server-side."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

from backend.shared.paths import BACKEND_DIR, DEFAULT_FIXTURE_DIR, PROJECT_ROOT

# The project-root .env is the documented location. backend/.env (the previous layout) is still
# read as a fallback, so an existing local setup keeps working. Real environment variables win.
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BACKEND_DIR / ".env")


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _strip_comment(value: str) -> str:
    """Drop trailing inline comments copied from .env.example (e.g. 'X=   # note')."""
    return value.split("#", 1)[0].strip()


def _env(name: str, default: str = "") -> str:
    return _strip_comment(os.getenv(name, default))


def feedback_form_url(value: str) -> str | None:
    """The team's Google Form for site feedback, or None. Only an https Google Forms address is
    accepted, so a typo or a stray value never puts some other link on the landing page."""
    value = value.strip()
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.username or parts.password:
        return None
    if parts.hostname == "forms.gle" and parts.path.strip("/"):
        return value
    if parts.hostname == "docs.google.com" and parts.path.startswith("/forms/"):
        return value
    return None


@dataclass(frozen=True)
class Settings:
    llm_provider_order: list[str] = field(
        default_factory=lambda: _csv(_env("LLM_PROVIDER_ORDER", "gemini,groq,fixture"))
    )
    gemini_api_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY"))
    gemini_model: str = field(default_factory=lambda: _env("GEMINI_MODEL"))
    groq_api_key: str = field(default_factory=lambda: _env("GROQ_API_KEY"))
    groq_model: str = field(default_factory=lambda: _env("GROQ_MODEL"))
    # Only for reasoning models (e.g. gpt-oss): "low" keeps JSON mode from returning nothing.
    groq_reasoning_effort: str = field(default_factory=lambda: _env("GROQ_REASONING_EFFORT"))
    llm_temperature: float = field(default_factory=lambda: float(_env("LLM_TEMPERATURE", "0.1")))
    llm_timeout_seconds: float = field(
        default_factory=lambda: float(_env("LLM_TIMEOUT_SECONDS", "60"))
    )
    llm_backoff_seconds: float = field(
        default_factory=lambda: float(_env("LLM_BACKOFF_SECONDS", "1.0"))
    )
    fixture_dir: Path = field(
        default_factory=lambda: Path(_env("FIXTURE_DIR") or str(DEFAULT_FIXTURE_DIR))
    )
    max_input_chars: int = field(default_factory=lambda: int(_env("MAX_INPUT_CHARS", "5000")))
    # AI routes per client IP per minute (raise only for local test runs from one machine).
    rate_limit_per_minute: int = field(
        default_factory=lambda: int(_env("RATE_LIMIT_PER_MINUTE", "10"))
    )
    session_ttl_minutes: int = field(
        default_factory=lambda: int(_env("SESSION_TTL_MINUTES", "120"))
    )
    # Built frontend to serve from the API (production container). Unset in development.
    frontend_dist: Path | None = field(
        default_factory=lambda: Path(_env("FRONTEND_DIST")) if _env("FRONTEND_DIST") else None
    )
    # Google Form where visitors leave feedback about the site (landing page). Unset: no section.
    feedback_form_url: str | None = field(
        default_factory=lambda: feedback_form_url(_env("FEEDBACK_FORM_URL"))
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _csv(_env("CORS_ORIGINS", "http://localhost:5173"))
    )


settings = Settings()
