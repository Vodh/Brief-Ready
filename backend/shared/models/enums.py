"""Shared enums. Mirrored in frontend/src/types/enums.ts: keep both in sync."""

from enum import StrEnum


class Status(StrEnum):
    CONFIRMED = "confirmed"
    UNCLEAR = "unclear"
    MISSING = "missing"


class SourceType(StrEnum):
    CLIENT_QUOTE = "client_quote"
    CLIENT_ANSWER = "client_answer"
    USER_EDIT = "user_edit"
    AI_SUGGESTION = "ai_suggestion"


class ReviewState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    DEFERRED = "deferred"
    REVIEW_NEEDED = "review_needed"


class Category(StrEnum):
    FEATURE = "feature"
    DELIVERABLE = "deliverable"
    CONSTRAINT = "constraint"
    DEADLINE = "deadline"
    RESPONSIBILITY = "responsibility"
    OTHER = "other"


class QuestionType(StrEnum):
    MULTIPLE_CHOICE = "multiple_choice"
    TEXT = "text"
    NUMBER = "number"
    DATE = "date"
    YES_NO = "yes_no"


class QuestionState(StrEnum):
    OPEN = "open"
    ANSWERED = "answered"
    DEFERRED = "deferred"
    HIDDEN = "hidden"  # made irrelevant by a decision; always carries a reason
    REMOVED = "removed"  # removed by the user; kept for history, never deleted


class DecisionAction(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    EDIT = "edit"
    DEFER = "defer"
    ANSWER = "answer"


class LockCategory(StrEnum):
    MUST_IMPLEMENT = "must_implement"
    MUST_NOT_IMPLEMENT = "must_not_implement"
    MUST_NOT_DECIDE_WITHOUT_APPROVAL = "must_not_decide_without_approval"


class Flag(StrEnum):
    """Known flags.

    RequirementRecord.flags is list[str], so new flags can be added without a migration.
    """

    VAGUE = "vague"
    CONFLICT = "conflict"
    IMPACT_REVIEW = "impact_review"
    LAUNCH_RISK = "launch_risk"
    INJECTION_SUSPECT = "injection_suspect"


class Actor(StrEnum):
    USER = "user"
    SYSTEM = "system"
    LLM = "llm"


class OrchestratorState(StrEnum):
    INPUT = "INPUT"
    EXTRACT = "EXTRACT"
    VALIDATE = "VALIDATE"
    REGISTER = "REGISTER"
    CLARIFY = "CLARIFY"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    LOCK = "LOCK"
    EXPORT = "EXPORT"
