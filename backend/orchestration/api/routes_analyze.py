"""POST /api/analyze and GET /api/sessions/{id}."""

import threading
import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.orchestration.state_machine import AnalysisUnavailable, InputRejected, analyze
from backend.shared.config import settings
from backend.shared.llm.base import LLMChain, default_chain
from backend.shared.models.session import ProjectSession
from backend.shared.store.session_store import SessionStore, store

router = APIRouter(prefix="/api")

# On the routes that call the LLM (analyze, readings, scenarios, follow-up rewording): per client
# IP, plus an overall cap that protects the free-tier quota even if client IPs are spoofed behind
# a proxy. The per-IP limit comes from RATE_LIMIT_PER_MINUTE (default 10).
RATE_LIMIT_PER_MINUTE = settings.rate_limit_per_minute
GLOBAL_LIMIT_PER_MINUTE = max(30, RATE_LIMIT_PER_MINUTE)


class AnalyzeBody(BaseModel):
    text: str = Field(min_length=1)


class RateLimiter:
    """Simple per-IP sliding window. In-memory, single process (MVP)."""

    def __init__(
        self, limit: int, window_seconds: float = 60.0, global_limit: int | None = None
    ) -> None:
        self.limit = limit
        self.global_limit = global_limit
        self.window = window_seconds
        self._hits: defaultdict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            hits, everyone = self._hits[key], self._hits["\0all"]
            for q in (hits, everyone):
                while q and now - q[0] > self.window:
                    q.popleft()
            if len(hits) >= self.limit:
                return False
            if self.global_limit is not None and len(everyone) >= self.global_limit:
                return False
            hits.append(now)
            everyone.append(now)
            return True


limiter = RateLimiter(RATE_LIMIT_PER_MINUTE, global_limit=GLOBAL_LIMIT_PER_MINUTE)


def check_rate(request: Request, rate: RateLimiter) -> None:
    """Refuse an LLM-using request over the per-IP or overall limit (HTTP 429)."""
    client = request.client.host if request.client else "unknown"
    if not rate.allow(client):
        raise HTTPException(429, "Too many AI requests right now. Try again in a minute.")


def get_store() -> SessionStore:
    return store


def get_limiter() -> RateLimiter:
    return limiter


@router.post("/analyze", response_model=ProjectSession)
def analyze_request(
    body: AnalyzeBody,
    request: Request,
    chain: Annotated[LLMChain, Depends(default_chain)],
    sessions: Annotated[SessionStore, Depends(get_store)],
    rate: Annotated[RateLimiter, Depends(get_limiter)],
) -> ProjectSession:
    check_rate(request, rate)
    try:
        session = analyze(body.text, chain, sessions.new_id(), settings.max_input_chars)
    except InputRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    except AnalysisUnavailable as exc:
        raise HTTPException(
            503, f"The AI analysis is unavailable right now ({exc}). Nothing was generated."
        ) from exc
    sessions.save(session)
    return session


@router.get("/sessions/{session_id}", response_model=ProjectSession)
def get_session(
    session_id: str, sessions: Annotated[SessionStore, Depends(get_store)]
) -> ProjectSession:
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "Session not found (it may have expired).")
    return session
