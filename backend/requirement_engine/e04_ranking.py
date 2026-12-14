"""E04: minimum clarification engine. Deterministic ranking: P(q) = max(1, D) * I * R / E.

D = dependent decisions (from E08), I = implementation impact, R = risk of guessing,
E = effort to answer. I/R/E are LLM suggestions already clamped to 1-5 by the Question model.
"""

from collections.abc import Callable, Iterable

from backend.shared.models.enums import QuestionState
from backend.shared.models.question import Question

DEFAULT_QUEUE_SIZE = 5


def priority(q: Question) -> float:
    return round(max(1, q.dependents_count) * q.impact * q.risk / q.effort, 4)


def with_dependents(
    questions: Iterable[Question], dependents_of: Callable[[str], list[str]]
) -> list[Question]:
    """Fill D from the dependency engine (questions without a decision_key get D = 0)."""
    return [
        q.model_copy(
            update={"dependents_count": len(dependents_of(q.decision_key)) if q.decision_key else 0}
        )
        for q in questions
    ]


def rank(questions: Iterable[Question]) -> list[Question]:
    """Return all questions with `priority` set, highest first (ties broken by id)."""
    scored = [q.model_copy(update={"priority": priority(q)}) for q in questions]
    return sorted(scored, key=lambda q: (-(q.priority or 0.0), q.id))


def queue(questions: Iterable[Question], size: int = DEFAULT_QUEUE_SIZE) -> list[Question]:
    """The short queue shown to the user: open questions first, then deferred ones (deferring
    keeps a question open). Hidden, answered and removed questions are not shown."""
    ranked = rank(questions)
    open_qs = [q for q in ranked if q.state is QuestionState.OPEN]
    deferred = [q for q in ranked if q.state is QuestionState.DEFERRED]
    return (open_qs + deferred)[:size]


def hide_irrelevant(
    questions: Iterable[Question], irrelevant: set[str], reason: str
) -> list[Question]:
    """Hide (never delete) open/deferred questions whose decision_key became irrelevant."""
    out = []
    for q in questions:
        if q.decision_key in irrelevant and q.state in (QuestionState.OPEN, QuestionState.DEFERRED):
            q = q.model_copy(update={"state": QuestionState.HIDDEN, "hidden_reason": reason})
        out.append(q)
    return out
