"""E11: agentic orchestrator, a deterministic state machine over our own engines.

INPUT -> EXTRACT -> VALIDATE -> REGISTER -> CLARIFY -> HUMAN_REVIEW
      -> (back to VALIDATE after human changes) -> LOCK -> EXPORT

`next_state` always picks the next state from the session state. The LLM is only called inside
a step (EXTRACT, VALIDATE's one quote retry, CLARIFY), never to decide what runs next.
"Agentic" means a planned loop over internal tools: no external actions, no messages,
and no code from user input.
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from backend.clarification_engine import e03_question_form as e03
from backend.decision_engine import e08_dependencies as e08
from backend.decision_engine import e09_semantic_lock as e09
from backend.requirement_engine import e01_extraction as e01
from backend.requirement_engine import e02_evidence as e02
from backend.requirement_engine import e04_ranking as e04
from backend.shared.llm.base import LLMChain, LLMResult
from backend.shared.models.enums import OrchestratorState, QuestionState, ReviewState, Status
from backend.shared.models.requirement import CandidateRequirement
from backend.shared.models.session import ProjectSession

S = OrchestratorState
_NO_LLM = LLMChain([])  # review steps never call the LLM
HIGH_PRIORITY = 27.0  # e.g. I=3, R=3, E=1, D=3: questions at or above this block LOCK


class InputRejected(ValueError):
    """The pasted text cannot be analysed (empty or too long)."""


class AnalysisUnavailable(RuntimeError):
    """No LLM provider could produce a valid extraction. Nothing is invented in its place."""


@dataclass
class RunContext:
    chain: LLMChain
    candidates: list[CandidateRequirement] = field(default_factory=list)
    report: e02.EvidenceReport | None = None
    unresolved: list[e02.RejectedCandidate] = field(default_factory=list)


def normalise_for_analysis(text: str) -> str:
    """The separate analysis copy (rule 3). Offsets never point into this."""
    text = unicodedata.normalize("NFKC", text)
    for curly, straight in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'")):
        text = text.replace(curly, straight)
    return re.sub(r"\s+", " ", text).strip()


def check_input(text: str, max_chars: int) -> None:
    if not text or not text.strip():
        raise InputRejected("Paste a project request to analyse.")
    if len(text) > max_chars:
        raise InputRejected(f"The request is {len(text)} characters; the limit is {max_chars}.")


# --- deterministic transitions ------------------------------------------------


def blockers(session: ProjectSession) -> list[str]:
    """What still stops the brief from being locked. Empty list -> ready to LOCK."""
    out = []
    review = [r.id for r in session.requirements if r.review_state is ReviewState.REVIEW_NEEDED]
    if review:
        out.append(f"Items need review: {', '.join(review)}")
    awaiting = [
        r.id
        for r in session.requirements
        if r.status is Status.CONFIRMED and r.review_state is ReviewState.PENDING
    ]
    if awaiting:
        out.append(f"Stated in the request, not signed off yet: {', '.join(awaiting)}")
    conflicts = [c.id for c in session.conflicts if not c.resolved]
    if conflicts:
        out.append(f"Unresolved conflicts: {', '.join(conflicts)}")
    urgent = [
        q.id
        for q in e04.rank(session.questions)
        if q.state is QuestionState.OPEN and (q.priority or 0) >= HIGH_PRIORITY
    ]
    if urgent:
        out.append(f"High-priority questions unanswered: {', '.join(urgent)}")
    return out


def next_state(session: ProjectSession) -> OrchestratorState:
    linear = {
        S.INPUT: S.EXTRACT,
        S.EXTRACT: S.VALIDATE,
        S.VALIDATE: S.REGISTER,
        S.REGISTER: S.CLARIFY,
        S.CLARIFY: S.HUMAN_REVIEW,
        S.LOCK: S.EXPORT,
        S.EXPORT: S.EXPORT,
    }
    if session.state in linear:
        return linear[session.state]
    # HUMAN_REVIEW: lock only when nothing blocks it; otherwise keep waiting for people.
    return S.LOCK if not blockers(session) else S.HUMAN_REVIEW


# --- steps --------------------------------------------------------------------


def _note_llm(session: ProjectSession, result: LLMResult[Any], step: str) -> ProjectSession:
    update: dict[str, object] = {}
    if result.from_fixture:
        update["used_saved_responses"] = True
    if step == "extract" and result.provider:
        update["model_used"] = f"{result.provider}/{result.model}"
    return session.model_copy(update=update) if update else session


def _extract(session: ProjectSession, ctx: RunContext) -> ProjectSession:
    result = e01.request_extraction(ctx.chain, session.original_text)
    if result.data is None:
        raise AnalysisUnavailable(result.error or "extraction failed")
    ctx.candidates = list(result.data.requirements)
    session = _note_llm(session, result, "extract")
    versions = {**session.prompt_versions, "system": "system_v1", "extract": "extract_v1"}
    return session.model_copy(update={"prompt_versions": versions})


def _validate(session: ProjectSession, ctx: RunContext) -> ProjectSession:
    report = e02.validate_candidates(session.original_text, ctx.candidates)
    accepted, unresolved = list(report.accepted), list(report.rejected)
    notices = list(session.notices)
    if unresolved:
        retry = e01.request_quote_retry(ctx.chain, session.original_text, unresolved)
        session = _note_llm(session, retry, "retry")
        session = session.model_copy(
            update={"prompt_versions": {**session.prompt_versions, "quote_retry": "quote_retry_v1"}}
        )
        if retry.data is not None:
            second = e02.validate_candidates(session.original_text, retry.data.requirements)
            dropped = len(unresolved) - len(second.accepted) - len(second.rejected)
            accepted += second.accepted
            unresolved = list(second.rejected)
            if dropped > 0:
                notices.append(
                    f"{dropped} AI-proposed item(s) were dropped: no supporting text was found."
                )
    ctx.report = e02.EvidenceReport(accepted, [])
    ctx.unresolved = unresolved
    return session.model_copy(update={"notices": notices})


def _register(session: ProjectSession, ctx: RunContext) -> ProjectSession:
    assert ctx.report is not None
    reg = e01.build_records(
        session.original_text,
        session.analysis_text,
        ctx.report.accepted,
        ctx.unresolved,
        [r.id for r in session.requirements],
    )
    return session.model_copy(
        update={
            "requirements": [*session.requirements, *reg.requirements],
            "conflicts": [*session.conflicts, *reg.conflicts],
            "notices": [*session.notices, *reg.notices],
        }
    )


def _clarify(session: ProjectSession, ctx: RunContext) -> ProjectSession:
    records = session.requirements
    existing = [q.id for q in session.questions]
    notices = list(session.notices)
    questions = []
    if e03.open_items(records):
        result = e03.request_questions(ctx.chain, session.original_text, records)
        session = _note_llm(session, result, "questions")
        if result.data is not None:
            questions = e03.build_questions(
                result.data.questions, records, existing, session.original_text
            )
        if not questions:
            questions = e03.fallback_questions(records, existing)
            notices.append(
                "Questions were made from standard templates (the AI step was unavailable)."
            )
        questions = e03.cover_open_items(records, questions, existing)
    ids = [*existing, *(q.id for q in questions)]
    questions = [
        *questions,
        *e03.type_questions(session.original_text, [*session.questions, *questions], ids),
    ]
    questions = e03.apply_type_suggestions(session.original_text, questions)
    questions = e03.refine_suggestions(session.original_text, questions)
    questions = e04.rank(e04.with_dependents([*session.questions, *questions], e08.dependents))
    records = e03.link_questions(records, questions)
    return session.model_copy(
        update={
            "questions": questions,
            "requirements": records,
            "lock": e09.build_lock(records),
            "notices": notices,
            "prompt_versions": {
                **session.prompt_versions,
                "questions": "_".join(e03.QUESTIONS_PROMPT),
            },
        }
    )


def _lock(session: ProjectSession, ctx: RunContext) -> ProjectSession:
    lock = e09.build_lock(session.requirements, session.scenarios)
    return session.model_copy(update={"lock": lock})


STEPS: dict[OrchestratorState, Callable[[ProjectSession, RunContext], ProjectSession]] = {
    S.EXTRACT: _extract,
    S.VALIDATE: _validate,
    S.REGISTER: _register,
    S.CLARIFY: _clarify,
    S.LOCK: _lock,
}


def run_until_review(session: ProjectSession, ctx: RunContext) -> ProjectSession:
    """Advance the machine until it needs people (HUMAN_REVIEW) or is ready to export."""
    while session.state not in (S.HUMAN_REVIEW, S.EXPORT):
        session = session.model_copy(update={"state": next_state(session)})
        step = STEPS.get(session.state)
        if step is not None:
            session = step(session, ctx)
    # Re-validate every invariant (evidence contract) on the final state.
    return ProjectSession.model_validate(session.model_dump())


def after_human_change(session: ProjectSession) -> ProjectSession:
    """HUMAN_REVIEW -> VALIDATE -> HUMAN_REVIEW, or on to LOCK -> EXPORT when nothing blocks.

    E07 has already re-validated and re-derived the session (its `refresh` is the VALIDATE step
    for human changes: no LLM is called). Any later change re-opens review from EXPORT.
    """
    session = session.model_copy(update={"state": S.HUMAN_REVIEW})
    if next_state(session) is S.LOCK:
        session = _lock(session.model_copy(update={"state": S.LOCK}), RunContext(chain=_NO_LLM))
        session = session.model_copy(update={"state": next_state(session)})
    return ProjectSession.model_validate(session.model_dump())


def analyze(text: str, chain: LLMChain, session_id: str, max_chars: int) -> ProjectSession:
    check_input(text, max_chars)
    session = ProjectSession(
        session_id=session_id,
        original_text=text,
        analysis_text=normalise_for_analysis(text),
        state=S.INPUT,
    )
    return run_until_review(session, RunContext(chain=chain))
