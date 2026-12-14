"""POST /api/sessions/{id}/decisions: approve, reject, edit or defer a requirement.

POST /api/sessions/{id}/decisions/{decision_id}/revert undoes one decision (history is kept).
Every change runs E07 (re-derive, re-rank, refresh lock, re-validate), then the orchestrator
picks the next state. Refused changes store nothing.
"""

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from backend.decision_engine import e07_decisions as e07
from backend.orchestration.api.routes_analyze import get_store
from backend.orchestration.state_machine import after_human_change, blockers
from backend.requirement_engine import e04_ranking as e04
from backend.shared.models.enums import DecisionAction
from backend.shared.models.question import Question
from backend.shared.models.session import ProjectSession
from backend.shared.store.session_store import SessionStore

router = APIRouter(prefix="/api")

NOT_FOUND = "Session not found (it may have expired)."


class DecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject", "edit", "defer"]
    target_id: str = Field(pattern=r"^REQ-\d{3,}$")
    changes: e07.RequirementChanges | None = None  # for "edit"
    note: str | None = Field(default=None, max_length=500)


class ReviewResult(BaseModel):
    """What every change returns: the new session, the decision made, and what's next."""

    session: ProjectSession
    decision_id: str | None  # None when nothing was decided (e.g. AI readings were generated)
    blockers: list[str]  # empty -> the brief can be locked
    queue: list[Question]  # the short ranked question queue (top 5)


def http_error(exc: e07.DecisionError) -> HTTPException:
    if isinstance(exc, e07.UnknownTarget):
        return HTTPException(404, str(exc))
    if isinstance(exc, e07.NotAllowed):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


def apply_change(
    sessions: SessionStore,
    session_id: str,
    change: Callable[[ProjectSession], e07.Outcome],
) -> ReviewResult:
    def run(session: ProjectSession) -> tuple[ProjectSession, str]:
        outcome = change(session)
        return after_human_change(outcome.session), outcome.decision_id

    try:
        result = sessions.update(session_id, run)
    except e07.DecisionError as exc:
        raise http_error(exc) from exc
    if result is None:
        raise HTTPException(404, NOT_FOUND)
    session, decision_id = result
    return ReviewResult(
        session=session,
        decision_id=decision_id,
        blockers=blockers(session),
        queue=e04.queue(session.questions),
    )


@router.post("/sessions/{session_id}/decisions", response_model=ReviewResult)
def post_decision(
    session_id: str, body: DecisionBody, sessions: Annotated[SessionStore, Depends(get_store)]
) -> ReviewResult:
    if body.action == "edit" and body.changes is None:
        raise HTTPException(422, "An edit needs `changes`.")
    action = DecisionAction(body.action)
    return apply_change(
        sessions,
        session_id,
        lambda s: e07.decide(s, body.target_id, action, changes=body.changes, note=body.note),
    )


@router.post("/sessions/{session_id}/decisions/{decision_id}/revert", response_model=ReviewResult)
def revert_decision(
    session_id: str, decision_id: str, sessions: Annotated[SessionStore, Depends(get_store)]
) -> ReviewResult:
    return apply_change(sessions, session_id, lambda s: e07.revert(s, decision_id))
