"""Clarifying question schema (E03 builds them, E04 ranks them)."""

import re
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.shared.models.enums import QuestionState, QuestionType, SourceType
from backend.shared.models.requirement import REQ_ID_PATTERN, ChangeEvent, utc_now

Q_ID_PATTERN = r"^Q-\d{3,}$"
SCORE_DEFAULT = 3
EXPLANATION_MAX = 300
SUGGESTION_MAX = 200
NOTE_MAX = 160  # one line on what an option gives and costs
BASIS_MAX = 200  # the request's own words a suggestion rests on
MAX_FOLLOW_UP_ROUND = 3  # a vague answer gets at most three easier follow-ups


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def normalise_suggestion(qtype: QuestionType, options: list[str], raw: object) -> str | None:
    """Turn an AI-proposed default answer into one the question can accept, or None.

    multiple_choice -> the matching option's exact text; yes_no -> "Yes" / "No";
    number -> a plain number; date -> YYYY-MM-DD; text -> trimmed text. Anything else is dropped,
    so a suggestion can never be an answer the form could not record.
    """
    if raw is None or isinstance(raw, bool) and qtype is not QuestionType.YES_NO:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if qtype is QuestionType.MULTIPLE_CHOICE:
        wanted = _plain(text)
        return next((o for o in options if _plain(o) == wanted), None)
    if qtype is QuestionType.YES_NO:
        word = _plain(text).split(" ")[0] if not isinstance(raw, bool) else ("yes" if raw else "no")
        return {"yes": "Yes", "true": "Yes", "no": "No", "false": "No"}.get(word)
    if qtype is QuestionType.NUMBER:
        try:
            number = float(text.replace(",", ""))
        except ValueError:
            return None
        return str(int(number)) if number.is_integer() else str(number)
    if qtype is QuestionType.DATE:
        return text if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else None
    return text[:SUGGESTION_MAX]


def clean_note(raw: object) -> str | None:
    text = " ".join(str(raw).split()) if raw is not None else ""
    if not text:
        return None
    return text if len(text) <= NOTE_MAX else text[: NOTE_MAX - 1].rstrip() + "…"


def note_keys(qtype: QuestionType, options: list[str]) -> list[str]:
    """The answers a question's trade-off notes can be about: its options, or Yes and No."""
    if qtype is QuestionType.MULTIPLE_CHOICE:
        return list(options)
    if qtype is QuestionType.YES_NO:
        return ["Yes", "No"]
    return []


def clean_explanation(raw: object) -> str | None:
    text = " ".join(str(raw).split()) if raw is not None else ""
    if not text:
        return None
    return text if len(text) <= EXPLANATION_MAX else text[: EXPLANATION_MAX - 1].rstrip() + "…"


SCORE_MIN = 1
SCORE_MAX = 5


def clamp_score(value: object) -> int:
    """I, R and E arrive from the LLM as suggestions.

    Clamp them to 1-5 and default to 3.
    """
    if value is None or isinstance(value, bool):
        return SCORE_DEFAULT
    try:
        number = round(float(str(value)))
    except ValueError:
        return SCORE_DEFAULT
    return max(SCORE_MIN, min(SCORE_MAX, number))


class Answer(BaseModel):
    """A recorded client answer.

    "Not decided yet" is an answer with not_decided=True and no value.
    """

    model_config = ConfigDict(extra="forbid")

    value: str | int | float | bool | None = None
    not_decided: bool = False
    custom: bool = False  # free-text answer outside the offered options
    source_type: SourceType = SourceType.CLIENT_ANSWER
    answered_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _value_matches_not_decided(self) -> "Answer":
        if self.not_decided and self.value is not None:
            raise ValueError("a 'Not decided yet' answer has no value")
        if not self.not_decided and self.value is None:
            raise ValueError("an answer needs a value unless it is 'Not decided yet'")
        if self.source_type not in (SourceType.CLIENT_ANSWER, SourceType.USER_EDIT):
            raise ValueError("answers come from the client or the user, never from the AI")
        return self


class _ScoredQuestion(BaseModel):
    impact: int = SCORE_DEFAULT
    risk: int = SCORE_DEFAULT
    effort: int = SCORE_DEFAULT

    @field_validator("impact", "risk", "effort", mode="before")
    @classmethod
    def _clamp(cls, value: object) -> int:
        return clamp_score(value)


class Question(_ScoredQuestion):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=Q_ID_PATTERN)
    text: str = Field(min_length=1)
    type: QuestionType
    options: list[str] = Field(default_factory=list)
    linked_requirements: list[str] = Field(default_factory=list)
    decision_area: str | None = None
    decision_key: str | None = None  # key in knowledge/dependency_map.yaml, if any
    # Plain-language "why this matters", and a beginner-friendly default answer. Both are AI or
    # template suggestions: the default only becomes an answer when a person picks it (rule 4).
    explanation: str | None = Field(default=None, max_length=EXPLANATION_MAX)
    suggested_answer: str | None = Field(default=None, max_length=SUGGESTION_MAX)
    # The request's own words the suggestion rests on: an exact slice of the original text,
    # checked in Python (E03). None when the suggestion is a general beginner default.
    suggestion_basis: str | None = Field(default=None, max_length=BASIS_MAX)
    # One line per answer on what it gives and what it costs ("Simplest, but no online sales").
    # Keys are the options (or "Yes"/"No"). Suggestions, never decisions.
    option_notes: dict[str, str] = Field(default_factory=dict)
    source_type: SourceType = SourceType.AI_SUGGESTION
    parent_question_id: str | None = Field(default=None, pattern=Q_ID_PATTERN)
    # 1-3 when this is an easier follow-up to a vague answer (the parent); 0 otherwise.
    follow_up_round: int = Field(default=0, ge=0, le=MAX_FOLLOW_UP_ROUND)
    # A yes/no follow-up that offers one concrete answer: "Yes" means this value.
    proposes: str | None = Field(default=None, max_length=SUGGESTION_MAX)
    dependents_count: int = Field(default=0, ge=0)  # D in P(q), filled by E08
    priority: float | None = Field(default=None, ge=0)  # filled by E04
    state: QuestionState = QuestionState.OPEN
    hidden_reason: str | None = None
    answer: Answer | None = None
    history: list[ChangeEvent] = Field(default_factory=list)

    @field_validator("linked_requirements")
    @classmethod
    def _req_ids(cls, ids: list[str]) -> list[str]:
        bad = [i for i in ids if not re.match(REQ_ID_PATTERN, i)]
        if bad:
            raise ValueError(f"invalid requirement ids: {bad}")
        return ids

    @model_validator(mode="after")
    def _consistency(self) -> "Question":
        if not self.linked_requirements and not self.decision_area:
            raise ValueError("a question must link to a requirement or a decision area")
        if self.type is QuestionType.MULTIPLE_CHOICE and len(self.options) < 2:
            raise ValueError("multiple_choice needs at least 2 options")
        if self.type is not QuestionType.MULTIPLE_CHOICE and self.options:
            raise ValueError("only multiple_choice questions carry options")
        if self.state is QuestionState.HIDDEN and not self.hidden_reason:
            raise ValueError("a hidden question must say why it was hidden")
        if self.state is QuestionState.ANSWERED and self.answer is None:
            raise ValueError("an answered question needs an answer")
        if self.answer is not None:
            _check_answer_type(self.type, self.options, self.answer)
        if self.suggested_answer is not None and (
            normalise_suggestion(self.type, self.options, self.suggested_answer)
            != self.suggested_answer
        ):
            raise ValueError("the suggested answer must be one the question can accept")
        allowed = note_keys(self.type, self.options)
        if any(k not in allowed for k in self.option_notes):
            raise ValueError("trade-off notes must be about the question's own answers")
        if any(not v.strip() or len(v) > NOTE_MAX for v in self.option_notes.values()):
            raise ValueError("a trade-off note is one short line")
        if self.suggestion_basis is not None and self.suggested_answer is None:
            raise ValueError("a suggestion basis needs a suggestion")
        if self.follow_up_round and not self.parent_question_id:
            raise ValueError("a follow-up round needs the question it follows")
        if self.proposes is not None and self.type is not QuestionType.YES_NO:
            raise ValueError("only a yes/no follow-up can propose an answer")
        return self


def _check_answer_type(qtype: QuestionType, options: list[str], answer: Answer) -> None:
    if answer.not_decided:
        return
    value = answer.value
    if answer.custom:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("a custom answer must be non-empty text")
        return
    if qtype is QuestionType.YES_NO and not isinstance(value, bool):
        raise ValueError("yes_no answers must be true or false")
    if qtype is QuestionType.NUMBER and (
        isinstance(value, bool) or not isinstance(value, int | float)
    ):
        raise ValueError("number answers must be numeric")
    if qtype is QuestionType.TEXT and not isinstance(value, str):
        raise ValueError("text answers must be text")
    if qtype is QuestionType.MULTIPLE_CHOICE and value not in options:
        raise ValueError("multiple_choice answers must be one of the options (or custom)")
    if qtype is QuestionType.DATE:
        if not isinstance(value, str):
            raise ValueError("date answers must be an ISO date string (YYYY-MM-DD)")
        date.fromisoformat(value)


class OptionNote(BaseModel):
    """One answer's trade-off, as the LLM proposes it. Untrusted: matched to real options."""

    model_config = ConfigDict(extra="ignore")

    option: str
    note: str


class QuestionCandidate(_ScoredQuestion):
    """One question as proposed by the LLM in E03. Untrusted until checked.

    The JSON schema shown to the LLM marks every field required so it fills in the scores;
    Python validation stays lenient (missing scores still default to 3).
    """

    model_config = ConfigDict(
        extra="ignore",
        json_schema_extra={
            "required": [
                "text",
                "type",
                "options",
                "linked_requirements",
                "decision_area",
                "decision_key",
                "explanation",
                "suggested_answer",
                "suggestion_quote",
                "option_notes",
                "impact",
                "risk",
                "effort",
            ]
        },
    )

    text: str = Field(min_length=1)
    type: QuestionType
    options: list[str] = Field(default_factory=list)
    linked_requirements: list[str] = Field(default_factory=list)
    decision_area: str | None = None
    decision_key: str | None = None  # key in knowledge/dependency_map.yaml, if any
    explanation: str | None = None
    suggested_answer: str | int | float | bool | None = None
    # Exact words from the request that the suggestion is based on, or null. Checked in Python.
    suggestion_quote: str | None = None
    option_notes: list[OptionNote] = Field(default_factory=list)


class QuestionsOutput(BaseModel):
    """The schema the E03 LLM call must return (evidence contract rule 9)."""

    model_config = ConfigDict(extra="ignore")

    questions: list[QuestionCandidate]
