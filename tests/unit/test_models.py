"""Phase 1: the schemas enforce the structural evidence contract."""

from typing import Any

import pytest
from pydantic import ValidationError

from backend.shared.models.enums import QuestionState, QuestionType, SourceType, Status
from backend.shared.models.interpretation import Interpretation
from backend.shared.models.question import Answer, Question, QuestionsOutput, clamp_score
from backend.shared.models.requirement import ExtractionOutput, RequirementRecord
from backend.shared.models.session import ProjectSession

ORIGINAL = "We need a modern website for our bakery by March 3."


def req(**overrides: Any) -> RequirementRecord:
    quote = "website for our bakery"
    start = ORIGINAL.index(quote)
    data: dict[str, Any] = {
        "id": "REQ-001",
        "text": "Build a website for the bakery",
        "category": "deliverable",
        "status": "confirmed",
        "source_type": "client_quote",
        "quote": quote,
        "span": (start, start + len(quote)),
        "decision_area": "deliverables",
    }
    data.update(overrides)
    return RequirementRecord(**data)


def question(**overrides: Any) -> Question:
    data: dict[str, Any] = {
        "id": "Q-001",
        "text": "How many pages?",
        "type": "number",
        "decision_area": "scope",
    }
    data.update(overrides)
    return Question(**data)


# --- RequirementRecord -------------------------------------------------------


def test_valid_confirmed_requirement() -> None:
    assert req().status is Status.CONFIRMED


def test_confirmed_without_quote_is_rejected() -> None:
    with pytest.raises(ValidationError, match="validated quote or a linked client answer"):
        req(quote=None, span=None)


def test_missing_with_quote_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Missing items have no quote"):
        req(status="missing")


def test_missing_without_quote_is_fine() -> None:
    r = req(status="missing", quote=None, span=None, source_type="ai_suggestion")
    assert r.quote is None


def test_ai_suggestion_cannot_be_confirmed() -> None:
    with pytest.raises(ValidationError, match="ai_suggestion"):
        req(source_type="ai_suggestion")


def test_quote_and_span_must_come_together() -> None:
    with pytest.raises(ValidationError, match="both"):
        req(status="unclear", span=None)


def test_span_length_must_match_quote() -> None:
    with pytest.raises(ValidationError, match="length"):
        req(span=(0, 3))


@pytest.mark.parametrize("bad_id", ["REQ-1", "req-001", "Q-001", "REQ-00A"])
def test_requirement_id_format(bad_id: str) -> None:
    with pytest.raises(ValidationError):
        req(id=bad_id)


def test_extra_fields_are_forbidden_on_records() -> None:
    with pytest.raises(ValidationError):
        req(confidence=0.99)


# --- ProjectSession ----------------------------------------------------------


def session(**overrides: Any) -> ProjectSession:
    data: dict[str, Any] = {
        "session_id": "s1",
        "original_text": ORIGINAL,
        "analysis_text": ORIGINAL.lower(),
        "requirements": [req()],
    }
    data.update(overrides)
    return ProjectSession(**data)


def test_session_accepts_exact_slice() -> None:
    assert session().requirements[0].quote == "website for our bakery"


def test_session_rejects_quote_not_in_original() -> None:
    fake = "website for our cafe"
    with pytest.raises(ValidationError, match="exact original slice"):
        session(requirements=[req(quote=fake, span=(10, 10 + len(fake)))])


def test_session_rejects_wrong_offsets() -> None:
    quote = "website for our bakery"
    with pytest.raises(ValidationError, match="exact original slice"):
        session(requirements=[req(span=(0, len(quote)))])


def test_original_text_is_immutable() -> None:
    s = session()
    with pytest.raises(ValidationError):
        s.original_text = "something else"


def test_duplicate_requirement_ids_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate"):
        session(requirements=[req(), req()])


def test_question_linking_unknown_requirement_rejected() -> None:
    with pytest.raises(ValidationError, match="unknown ids"):
        session(questions=[question(linked_requirements=["REQ-999"])])


def test_interpretation_for_unknown_requirement_rejected() -> None:
    interp = Interpretation(
        requirement_id="REQ-002",
        options=[
            {"id": "a", "label": "Instant", "description": "Orders confirm at once"},
            {"id": "b", "label": "Approval", "description": "Owner approves each order"},
        ],
    )
    with pytest.raises(ValidationError, match="unknown ids"):
        session(interpretations=[interp])


# --- Questions & answers -----------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, 3), (0, 1), (9, 5), ("4", 4), (2.6, 3), ("high", 3), (True, 3)],
)
def test_scores_are_clamped_with_default(raw: object, expected: int) -> None:
    assert clamp_score(raw) == expected
    assert question(impact=raw).impact == expected


def test_question_needs_a_link() -> None:
    with pytest.raises(ValidationError, match="link"):
        question(decision_area=None)


def test_multiple_choice_needs_two_options() -> None:
    with pytest.raises(ValidationError, match="at least 2"):
        question(type="multiple_choice", options=["only one"])


def test_hidden_question_needs_reason() -> None:
    with pytest.raises(ValidationError, match="why"):
        question(state="hidden")
    assert question(state="hidden", hidden_reason="Pay at pickup chosen").state is (
        QuestionState.HIDDEN
    )


def test_not_decided_yet_has_no_value() -> None:
    assert Answer(not_decided=True).value is None
    with pytest.raises(ValidationError):
        Answer(not_decided=True, value="x")
    with pytest.raises(ValidationError):
        Answer()


def test_answers_never_come_from_ai() -> None:
    with pytest.raises(ValidationError, match="never from the AI"):
        Answer(value="x", source_type=SourceType.AI_SUGGESTION)


@pytest.mark.parametrize(
    ("qtype", "options", "value", "ok"),
    [
        ("number", [], 5, True),
        ("number", [], True, False),
        ("number", [], "five", False),
        ("yes_no", [], False, True),
        ("yes_no", [], "yes", False),
        ("date", [], "2026-03-03", True),
        ("date", [], "next week", False),
        ("multiple_choice", ["Online", "At pickup"], "At pickup", True),
        ("multiple_choice", ["Online", "At pickup"], "Bitcoin", False),
        ("text", [], "Blue and white", True),
    ],
)
def test_answer_type_matches_question(
    qtype: str, options: list[str], value: object, ok: bool
) -> None:
    def build() -> Question:
        return question(type=qtype, options=options, state="answered", answer=Answer(value=value))

    if ok:
        assert build().type is QuestionType(qtype)
    else:
        with pytest.raises(ValidationError):
            build()


def test_custom_answer_allowed_outside_options() -> None:
    q = question(
        type="multiple_choice",
        options=["Online", "At pickup"],
        state="answered",
        answer=Answer(value="Bank transfer", custom=True),
    )
    assert q.answer is not None and q.answer.custom


# --- LLM output schemas ------------------------------------------------------


def test_extraction_output_ignores_extra_keys_but_rejects_bad_enums() -> None:
    ok = ExtractionOutput.model_validate(
        {
            "requirements": [
                {
                    "text": "Website",
                    "quote": "website",
                    "category": "deliverable",
                    "proposed_status": "confirmed",
                    "decision_area": "deliverables",
                    "chatter": "ignored",
                }
            ]
        }
    )
    assert ok.requirements[0].category == "deliverable"
    with pytest.raises(ValidationError):
        ExtractionOutput.model_validate(
            {
                "requirements": [
                    {
                        "text": "x",
                        "category": "wishlist",
                        "proposed_status": "confirmed",
                        "decision_area": "goal",
                    }
                ]
            }
        )


def test_questions_output_clamps_scores() -> None:
    out = QuestionsOutput.model_validate(
        {"questions": [{"text": "Deadline?", "type": "date", "impact": 12, "effort": None}]}
    )
    assert out.questions[0].impact == 5
    assert out.questions[0].effort == 3


# --- Rule 1 as amended: a client answer can confirm an item -------------------


def answered_question(**overrides: Any) -> Question:
    data: dict[str, Any] = {
        "id": "Q-001",
        "text": "How will customers pay?",
        "type": "multiple_choice",
        "options": ["Online", "In person"],
        "linked_requirements": ["REQ-002"],
        "state": "answered",
        "answer": Answer(value="In person"),
    }
    data.update(overrides)
    return Question(**data)


def answer_confirmed(**overrides: Any) -> RequirementRecord:
    data: dict[str, Any] = {
        "id": "REQ-002",
        "text": "Customers pay in person at pickup",
        "category": "feature",
        "status": "confirmed",
        "source_type": "client_answer",
        "decision_area": "functions_and_content",
        "linked_questions": ["Q-001"],
    }
    data.update(overrides)
    return RequirementRecord(**data)


def test_client_answer_can_confirm_without_quote() -> None:
    s = session(requirements=[req(), answer_confirmed()], questions=[answered_question()])
    assert s.requirements[1].status is Status.CONFIRMED


def test_answer_confirmation_needs_a_linked_question() -> None:
    with pytest.raises(ValidationError, match="linked client answer"):
        answer_confirmed(linked_questions=[])


def test_user_edit_cannot_confirm_without_quote() -> None:
    with pytest.raises(ValidationError, match="linked client answer"):
        answer_confirmed(source_type="user_edit")


def test_answer_confirmation_needs_the_question_actually_answered() -> None:
    open_q = answered_question(state="open", answer=None)
    with pytest.raises(ValidationError, match="no linked question is answered"):
        session(requirements=[req(), answer_confirmed()], questions=[open_q])


def test_not_decided_answer_cannot_confirm() -> None:
    undecided = answered_question(answer=Answer(not_decided=True))
    with pytest.raises(ValidationError, match="no linked question is answered"):
        session(requirements=[req(), answer_confirmed()], questions=[undecided])
