"""Beginner-friendly questions: plain explanations and suggested answers.

A suggested answer is a default for someone with no experience. Code checks that it fits the
question, it is labelled as an AI suggestion in the brief, and it is never an answer until a
person picks it.
"""

from typing import Any

import pytest
from pydantic import ValidationError

from backend.clarification_engine.e03_question_form import build_questions
from backend.decision_engine import e07_decisions as e07
from backend.orchestration.e10_brief_generator import render_brief
from backend.orchestration.state_machine import analyze
from backend.shared.models.enums import QuestionState, QuestionType
from backend.shared.models.question import (
    EXPLANATION_MAX,
    Question,
    QuestionCandidate,
    clean_explanation,
    normalise_suggestion,
)
from backend.shared.models.requirement import RequirementRecord
from backend.shared.models.session import ProjectSession
from tests.helpers import SAMPLE_TEXT, fixture_chain

MC = QuestionType.MULTIPLE_CHOICE
RECORDS = [
    RequirementRecord(
        id="REQ-001",
        text="Budget",
        category="constraint",
        status="missing",
        source_type="ai_suggestion",
        decision_area="budget_and_resources",
    )
]


def qc(**kw: Any) -> QuestionCandidate:
    data: dict[str, Any] = {"text": "Q?", "type": "text", "linked_requirements": ["REQ-001"]}
    data.update(kw)
    return QuestionCandidate(**data)


@pytest.mark.parametrize(
    ("qtype", "options", "raw", "expected"),
    [
        (MC, ["1 round", "2 rounds"], "2 Rounds", "2 rounds"),  # matched to the option's text
        (MC, ["1 round", "2 rounds"], "5 rounds", None),  # not an option: dropped
        (QuestionType.YES_NO, [], "yes, keep it simple", "Yes"),
        (QuestionType.YES_NO, [], False, "No"),
        (QuestionType.YES_NO, [], "maybe", None),
        (QuestionType.NUMBER, [], "1,500", "1500"),
        (QuestionType.NUMBER, [], "a lot", None),
        (QuestionType.DATE, [], "2027-03-10", "2027-03-10"),
        (QuestionType.DATE, [], "next March", None),
        (QuestionType.TEXT, [], "  Just me  ", "Just me"),
        (QuestionType.TEXT, [], "", None),
        (QuestionType.TEXT, [], None, None),
    ],
)
def test_suggestion_must_fit_the_question(
    qtype: QuestionType, options: list[str], raw: object, expected: str | None
) -> None:
    assert normalise_suggestion(qtype, options, raw) == expected


def test_explanation_is_trimmed_and_capped() -> None:
    assert clean_explanation("  why   it\nmatters ") == "why it matters"
    assert clean_explanation("") is None
    long = clean_explanation("word " * 200)
    assert long is not None and len(long) <= EXPLANATION_MAX and long.endswith("…")


def test_model_rejects_a_suggestion_the_question_cannot_accept() -> None:
    with pytest.raises(ValidationError):
        Question(
            id="Q-001",
            text="Rounds?",
            type=MC,
            options=["1 round", "2 rounds"],
            decision_area="scope",
            suggested_answer="5 rounds",
        )


def test_build_keeps_valid_suggestions_and_drops_invalid_ones() -> None:
    out = build_questions(
        [
            qc(
                text="How many rounds of changes?",
                type="multiple_choice",
                options=["1 round", "2 rounds"],
                explanation="Agreeing this avoids extra costs.",
                suggested_answer="2 rounds",
            ),
            qc(
                text="Which budget?",
                type="multiple_choice",
                options=["Small", "Large"],
                suggested_answer="Medium",
            ),
        ],
        RECORDS,
    )
    assert out[0].suggested_answer == "2 rounds"
    assert out[0].explanation == "Agreeing this avoids extra costs."
    assert out[1].suggested_answer is None  # not one of the options


def test_known_decision_falls_back_to_the_map_default_and_why() -> None:
    [q] = build_questions([qc(text="How will they pay?", decision_key="payment_model")], RECORDS)
    assert q.options == ["Online", "In person"]
    assert q.suggested_answer == "In person"  # dependency_map.yaml `suggested`
    assert q.explanation and "payment" in q.explanation.lower()


@pytest.fixture
def base() -> ProjectSession:
    return analyze(SAMPLE_TEXT, fixture_chain(), "suggestions", 5000)


def _with_suggestion(s: ProjectSession) -> Question:
    return next(q for q in s.questions if q.type is MC and q.suggested_answer)


def test_suggestions_are_never_answers(base: ProjectSession) -> None:
    suggested = [q for q in base.questions if q.suggested_answer]
    assert suggested, "the example's saved questions carry suggestions"
    assert all(q.answer is None and q.state is not QuestionState.ANSWERED for q in suggested)


def test_rewording_a_question_drops_its_ai_explanation_and_suggestion(
    base: ProjectSession,
) -> None:
    q = _with_suggestion(base)
    out = e07.edit_question(base, q.id, e07.QuestionChanges(text="Reworded by the user?"))
    edited = next(x for x in out.session.questions if x.id == q.id)
    assert edited.suggested_answer is None and edited.explanation is None
    restored = e07.revert(out.session, out.decision_id).session  # undo brings them back
    back = next(x for x in restored.questions if x.id == q.id)
    assert back.suggested_answer == q.suggested_answer and back.explanation == q.explanation


def test_changing_options_keeps_the_suggestion_only_if_it_still_fits(
    base: ProjectSession,
) -> None:
    q = _with_suggestion(base)
    kept = e07.edit_question(base, q.id, e07.QuestionChanges(options=[*q.options, "Extra"]))
    assert next(x for x in kept.session.questions if x.id == q.id).suggested_answer == (
        q.suggested_answer
    )
    others = [o for o in q.options if o != q.suggested_answer] + ["Extra"]
    dropped = e07.edit_question(base, q.id, e07.QuestionChanges(options=others))
    assert next(x for x in dropped.session.questions if x.id == q.id).suggested_answer is None


def test_brief_lists_open_questions_as_to_be_confirmed_with_labelled_suggestion(
    base: ProjectSession,
) -> None:
    md = render_brief(base).markdown
    section = md.split("## Remaining questions for the client", 1)[1].split("## ", 1)[0]
    q = _with_suggestion(base)
    assert f"{q.text} **To be confirmed.**" in section
    assert f"Suggested for beginners: {q.suggested_answer} (AI suggestion, not agreed)" in section
    assert "Why it matters:" in section


def test_answered_question_leaves_the_remaining_list(base: ProjectSession) -> None:
    q = _with_suggestion(base)
    assert q.suggested_answer is not None
    s = e07.answer(base, q.id, q.suggested_answer).session  # the person picks the suggestion
    section = render_brief(s).markdown.split("## Remaining questions for the client", 1)[1]
    assert q.text not in section.split("## ", 1)[0]
