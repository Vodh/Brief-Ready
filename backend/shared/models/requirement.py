"""RequirementRecord ("Requirement DNA") and ChangeEvent. See

The validators here enforce the structural part of the evidence contract.
Checking that a quote really is a slice of the original text happens in
ProjectSession (models/session.py) and in E02, never by trusting the LLM.
"""

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.shared.models.enums import Actor, Category, ReviewState, SourceType, Status

REQ_ID_PATTERN = r"^REQ-\d{3,}$"


def utc_now() -> datetime:
    return datetime.now(UTC)


class ChangeEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: datetime = Field(default_factory=utc_now)
    actor: Actor
    action: str = Field(min_length=1)
    source_type: SourceType
    field: str | None = None
    before: str | None = None
    after: str | None = None
    note: str | None = None


class RequirementRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=REQ_ID_PATTERN)
    text: str = Field(min_length=1)
    category: Category
    status: Status
    source_type: SourceType
    quote: str | None = Field(default=None, min_length=1)
    span: tuple[int, int] | None = None
    decision_area: str = Field(min_length=1)
    open_detail: str | None = None
    review_state: ReviewState = ReviewState.PENDING
    flags: list[str] = Field(default_factory=list)
    linked_questions: list[str] = Field(default_factory=list)
    history: list[ChangeEvent] = Field(default_factory=list)

    @model_validator(mode="after")
    def _evidence_contract(self) -> "RequirementRecord":
        if (self.quote is None) != (self.span is None):
            raise ValueError("quote and span must both be set or both be empty")
        if self.span is not None and self.quote is not None:
            start, end = self.span
            if start < 0 or end <= start:
                raise ValueError(f"invalid span {self.span}: need 0 <= start < end")
            if end - start != len(self.quote):
                raise ValueError("span length does not match quote length")
        if self.status is Status.MISSING and self.quote is not None:
            raise ValueError("Missing items have no quote (evidence contract rule 2)")
        if self.status is Status.CONFIRMED:
            # Rule 1, as amended 2026-12-06 (docs/decisions.md): Confirmed needs evidence, either a
            # validated quote from the request or a recorded client answer to a linked question.
            if self.quote is None and not (
                self.source_type is SourceType.CLIENT_ANSWER and self.linked_questions
            ):
                raise ValueError(
                    "Confirmed requires a validated quote or a linked client answer "
                    "(evidence contract rule 1)"
                )
            if self.source_type is SourceType.AI_SUGGESTION:
                raise ValueError(
                    "an ai_suggestion can never be Confirmed (evidence contract rule 4)"
                )
        return self


class CandidateRequirement(BaseModel):
    """One requirement as proposed by the LLM in E01. Untrusted until E02 validates it."""

    model_config = ConfigDict(
        extra="ignore",
        json_schema_extra={
            "required": [
                "text",
                "quote",
                "category",
                "proposed_status",
                "decision_area",
                "open_detail",
            ]
        },
    )

    text: str = Field(min_length=1)
    quote: str | None = None
    start: int | None = None
    end: int | None = None
    category: Category
    proposed_status: Status
    decision_area: str = Field(min_length=1)
    open_detail: str | None = None


class ExtractionOutput(BaseModel):
    """The schema the E01 LLM call must return (evidence contract rule 9)."""

    model_config = ConfigDict(extra="ignore")

    requirements: list[CandidateRequirement]
