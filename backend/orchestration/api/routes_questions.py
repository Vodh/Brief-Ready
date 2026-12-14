"""Questions for a session.

GET  /api/sessions/{id}/questions               ranked queue (top 5), all questions, blockers
POST /api/sessions/{id}/questions/{qid}/answer  answer, or "Not decided yet"
POST /api/sessions/{id}/questions               add / edit / remove / defer a question
GET  /api/sessions/{id}/questions/{qid}/what-if what each offered answer would change (preview)
POST /api/sessions/{id}/questions/{qid}/what-if what one typed answer would change (preview)
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.clarification_engine import e03_question_form as e03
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
from backend.shared.models.question import Question
from backend.shared.models.session import ProjectSession
from backend.shared.store.session_store import SessionStore

router = APIRouter(prefix="/api")


class QuestionQueue(BaseModel):
    queue: list[Question]  # what to ask next: open first, then deferred
    questions: list[Question]  # every question, ranked, including hidden/answered/removed
    blockers: list[str]


class AnswerBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str | bool | int | float | None = None
    not_decided: bool = False  # "Not decided yet"
    custom: bool = False  # free text outside the offered options


class QuestionOp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["add", "edit", "remove", "defer"]
    question_id: str | None = Field(default=None, pattern=r"^Q-\d{3,}$")
    question: e07.QuestionDraft | None = None  # for "add"
    changes: e07.QuestionChanges | None = None  # for "edit"


@router.get("/sessions/{session_id}/questions", response_model=QuestionQueue)
def get_questions(
    session_id: str, sessions: Annotated[SessionStore, Depends(get_store)]
) -> QuestionQueue:
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(404, NOT_FOUND)
    return QuestionQueue(
        queue=e04.queue(session.questions),
        questions=e04.rank(session.questions),
        blockers=blockers(session),
    )


@router.post("/sessions/{session_id}/questions/{question_id}/answer", response_model=ReviewResult)
def answer_question(
    session_id: str,
    question_id: str,
    body: AnswerBody,
    request: Request,
    chain: Annotated[LLMChain, Depends(default_chain)],
    sessions: Annotated[SessionStore, Depends(get_store)],
    rate: Annotated[RateLimiter, Depends(get_limiter)],
) -> ReviewResult:
    """Record the answer. If code finds it too vague, the answer also asks an easier follow-up;
    the AI may then reword that follow-up (one call, outside the store lock). The answer is
    stored first, so a slow or failing AI never loses it."""
    result = apply_change(
        sessions,
        session_id,
        lambda s: e07.answer(
            s, question_id, body.value, not_decided=body.not_decided, custom=body.custom
        ),
    )
    drafts = e07.new_clarifying_follow_ups(result.session, result.decision_id)
    if not drafts:
        return result
    try:
        check_rate(request, rate)
    except HTTPException:
        return result  # over the AI limit: keep the code-written follow-up
    draft = drafts[0]
    parent = next(q for q in result.session.questions if q.id == draft.parent_question_id)
    reworded, saved = e03.reword_follow_up(chain, result.session.original_text, parent, draft)

    def swap(s: ProjectSession) -> tuple[ProjectSession, None]:
        out = e07.reword_follow_up(s, draft, reworded)
        if saved and out is not s:
            out = out.model_copy(update={"used_saved_responses": True})
        return out, None

    updated = sessions.update(session_id, swap)
    if updated is None:
        return result
    session = updated[0]
    return ReviewResult(
        session=session,
        decision_id=result.decision_id,
        blockers=blockers(session),
        queue=e04.queue(session.questions),
    )


@router.post("/sessions/{session_id}/questions", response_model=ReviewResult)
def change_questions(
    session_id: str, body: QuestionOp, sessions: Annotated[SessionStore, Depends(get_store)]
) -> ReviewResult:
    qid = body.question_id
    if body.op == "add":
        draft = body.question
        if draft is None:
            raise HTTPException(422, "Adding a question needs `question`.")
        return apply_change(sessions, session_id, lambda s: e07.add_question(s, draft))
    if qid is None:
        raise HTTPException(422, f"`{body.op}` needs `question_id`.")
    if body.op == "edit":
        changes = body.changes
        if changes is None:
            raise HTTPException(422, "An edit needs `changes`.")
        return apply_change(sessions, session_id, lambda s: e07.edit_question(s, qid, changes))

    def change(s: ProjectSession) -> e07.Outcome:
        if body.op == "remove":
            return e07.remove_question(s, qid)
        return e07.defer_question(s, qid)

    return apply_change(sessions, session_id, change)


def _session(sessions: SessionStore, session_id: str) -> ProjectSession:
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(404, NOT_FOUND)
    return session


@router.get("/sessions/{session_id}/questions/{question_id}/what-if", response_model=e12.WhatIf)
def what_if(
    session_id: str, question_id: str, sessions: Annotated[SessionStore, Depends(get_store)]
) -> e12.WhatIf:
    """Preview what each offered answer would change. Nothing is recorded (no LLM call)."""
    try:
        return e12.question_what_if(_session(sessions, session_id), question_id)
    except e07.DecisionError as exc:
        raise http_error(exc) from exc


@router.post(
    "/sessions/{session_id}/questions/{question_id}/what-if", response_model=e12.WhatIfOutcome
)
def what_if_answer(
    session_id: str,
    question_id: str,
    body: AnswerBody,
    sessions: Annotated[SessionStore, Depends(get_store)],
) -> e12.WhatIfOutcome:
    """Preview one typed answer. Nothing is recorded (no LLM call)."""
    if body.not_decided or body.value is None:
        raise HTTPException(422, "Give an answer to preview.")
    try:
        return e12.one_answer(
            _session(sessions, session_id), question_id, body.value, custom=body.custom
        )
    except e07.DecisionError as exc:
        raise http_error(exc) from exc
