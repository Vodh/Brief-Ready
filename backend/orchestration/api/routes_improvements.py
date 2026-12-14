"""Phase 7 improvements: Parallel Reality (E05), scenarios (E06) and conflict handling (E07/E08).

Generating readings or scenarios is one LLM call. It runs outside the store lock, and the result
is merged in afterwards (if another request already added them, those are kept). Generated items
are AI suggestions only. Choosing one is a reversible Decision, like every other review action.
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.decision_engine import e05_parallel_reality as e05
from backend.decision_engine import e06_scenarios as e06
from backend.decision_engine import e07_decisions as e07
from backend.decision_engine import e12_what_if as e12
from backend.orchestration.api.routes_analyze import RateLimiter, check_rate, get_limiter, get_store
from backend.orchestration.api.routes_review import (
    NOT_FOUND,
    ReviewResult,
    apply_change,
    http_error,
)
from backend.orchestration.state_machine import blockers
from backend.requirement_engine import e04_ranking as e04
from backend.shared.llm.base import LLMChain, default_chain
from backend.shared.models.session import ProjectSession
from backend.shared.store.session_store import SessionStore

router = APIRouter(prefix="/api")

RID = r"^REQ-\d{3,}$"


class ChooseReadingBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    option_id: str = Field(min_length=1, max_length=10)


class ChooseResponseBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    response_id: str = Field(min_length=1, max_length=60)


class DismissBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(default=None, max_length=500)


def _carry(target: ProjectSession, produced: ProjectSession) -> dict[str, object]:
    """Provenance the generation step added: prompt versions, saved-response flag, notices."""
    return {
        "prompt_versions": {**target.prompt_versions, **produced.prompt_versions},
        "used_saved_responses": target.used_saved_responses or produced.used_saved_responses,
        "notices": [*target.notices, *(n for n in produced.notices if n not in target.notices)],
    }


def _generate(
    sessions: SessionStore,
    session_id: str,
    produce: Callable[[ProjectSession], ProjectSession],
    merge: Callable[[ProjectSession, ProjectSession], ProjectSession],
) -> ReviewResult:
    current = sessions.get(session_id)
    if current is None:
        raise HTTPException(404, NOT_FOUND)
    try:
        produced = produce(current)  # the LLM call, outside the store lock
    except e07.DecisionError as exc:
        raise http_error(exc) from exc
    except e05.ReadingsUnavailable as exc:
        raise HTTPException(
            503, f"The AI step is unavailable right now ({exc}). Nothing was added."
        ) from exc
    result = sessions.update(session_id, lambda s: (merge(s, produced), None))
    if result is None:
        raise HTTPException(404, NOT_FOUND)
    session = result[0]
    return ReviewResult(
        session=session,
        decision_id=None,
        blockers=blockers(session),
        queue=e04.queue(session.questions),
    )


@router.post("/sessions/{session_id}/interpretations/{req_id}", response_model=ReviewResult)
def post_interpretations(
    session_id: str,
    req_id: Annotated[str, Path(pattern=RID)],
    request: Request,
    chain: Annotated[LLMChain, Depends(default_chain)],
    sessions: Annotated[SessionStore, Depends(get_store)],
    rate: Annotated[RateLimiter, Depends(get_limiter)],
) -> ReviewResult:
    """Parallel Reality: 2-3 possible readings of one unclear item (AI suggestions)."""
    check_rate(request, rate)

    def merge(s: ProjectSession, produced: ProjectSession) -> ProjectSession:
        if any(i.requirement_id == req_id for i in s.interpretations):
            return s
        new = [i for i in produced.interpretations if i.requirement_id == req_id]
        return s.model_copy(
            update={"interpretations": [*s.interpretations, *new], **_carry(s, produced)}
        )

    return _generate(sessions, session_id, lambda s: e05.interpret(chain, s, req_id), merge)


@router.post("/sessions/{session_id}/interpretations/{req_id}/choose", response_model=ReviewResult)
def choose_reading(
    session_id: str,
    req_id: Annotated[str, Path(pattern=RID)],
    body: ChooseReadingBody,
    sessions: Annotated[SessionStore, Depends(get_store)],
) -> ReviewResult:
    return apply_change(sessions, session_id, lambda s: e05.choose(s, req_id, body.option_id))


@router.post("/sessions/{session_id}/scenarios", response_model=ReviewResult)
def post_scenarios(
    session_id: str,
    request: Request,
    chain: Annotated[LLMChain, Depends(default_chain)],
    sessions: Annotated[SessionStore, Depends(get_store)],
    rate: Annotated[RateLimiter, Depends(get_limiter)],
) -> ReviewResult:
    """Scenario cards from the curated bank (the AI only rewords them, plus at most one extra)."""
    check_rate(request, rate)

    def merge(s: ProjectSession, produced: ProjectSession) -> ProjectSession:
        if e06.offered(s):
            return s
        return s.model_copy(update={"scenarios": produced.scenarios, **_carry(s, produced)})

    return _generate(sessions, session_id, lambda s: e06.offer(chain, s), merge)


@router.post("/sessions/{session_id}/scenarios/{scenario_id}/choose", response_model=ReviewResult)
def choose_response(
    session_id: str,
    scenario_id: str,
    body: ChooseResponseBody,
    sessions: Annotated[SessionStore, Depends(get_store)],
) -> ReviewResult:
    return apply_change(
        sessions, session_id, lambda s: e06.choose(s, scenario_id, body.response_id)
    )


@router.post("/sessions/{session_id}/conflicts/{conflict_id}/dismiss", response_model=ReviewResult)
def dismiss_conflict(
    session_id: str,
    conflict_id: str,
    body: DismissBody,
    sessions: Annotated[SessionStore, Depends(get_store)],
) -> ReviewResult:
    """The person checked a flagged contradiction and decided both items can stand."""
    return apply_change(
        sessions, session_id, lambda s: e07.dismiss_conflict(s, conflict_id, body.note)
    )


@router.get("/sessions/{session_id}/scenarios/{scenario_id}/what-if", response_model=e12.WhatIf)
def scenario_what_if(
    session_id: str, scenario_id: str, sessions: Annotated[SessionStore, Depends(get_store)]
) -> e12.WhatIf:
    """Preview what each response to a scenario would change. Nothing is recorded."""
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(404, NOT_FOUND)
    try:
        return e12.scenario_what_if(session, scenario_id)
    except e07.DecisionError as exc:
        raise http_error(exc) from exc
