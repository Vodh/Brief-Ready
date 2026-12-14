"""E03: question post-processing, prerequisites and fallback."""

from typing import Any

from backend.clarification_engine.e03_question_form import (
    build_questions,
    build_questions_prompt,
    fallback_questions,
    link_questions,
    open_items,
)
from backend.shared.models.enums import QuestionType
from backend.shared.models.question import QuestionCandidate
from backend.shared.models.requirement import RequirementRecord

TEXT = "Customers order online. Make it modern."


def rec(rid: str, status: str, **kw: Any) -> RequirementRecord:
    data: dict[str, Any] = {
        "id": rid,
        "text": f"item {rid}",
        "category": "feature",
        "status": status,
        "source_type": "ai_suggestion" if status == "missing" else "client_quote",
        "decision_area": "functions_and_content",
    }
    if status != "missing":
        data.update(quote="modern", span=(TEXT.index("modern"), TEXT.index("modern") + 6))
    data.update(kw)
    return RequirementRecord(**data)


RECORDS = [
    rec("REQ-001", "unclear"),
    rec("REQ-002", "missing", decision_area="budget_and_resources"),
    rec("REQ-003", "confirmed"),
]


def qc(**kw: Any) -> QuestionCandidate:
    data: dict[str, Any] = {"text": "Q?", "type": "text", "linked_requirements": ["REQ-001"]}
    data.update(kw)
    return QuestionCandidate(**data)


def test_open_items_are_unclear_and_missing_only() -> None:
    assert [r.id for r in open_items(RECORDS)] == ["REQ-001", "REQ-002"]


def test_unknown_links_dropped_and_unanchored_questions_skipped() -> None:
    out = build_questions(
        [
            qc(text="A?", linked_requirements=["REQ-001", "REQ-999"]),
            qc(text="B?", linked_requirements=[]),
        ],
        RECORDS,
    )
    assert [x.text for x in out] == ["A?"]
    assert out[0].linked_requirements == ["REQ-001"]
    assert out[0].decision_area == "functions_and_content"  # taken from the linked item


def test_type_and_options_made_consistent() -> None:
    out = build_questions(
        [
            qc(text="One option?", type="multiple_choice", options=["only"]),
            qc(text="Text with options?", type="text", options=["a", "b"]),
        ],
        RECORDS,
    )
    assert out[0].type is QuestionType.TEXT and out[0].options == []
    assert out[1].options == []


def test_known_decision_key_forces_matching_options() -> None:
    out = build_questions(
        [qc(text="How will they pay?", type="text", decision_key="payment_model")], RECORDS
    )
    assert out[0].type is QuestionType.MULTIPLE_CHOICE
    assert out[0].options == ["Online", "In person"]


def test_unknown_decision_key_is_dropped() -> None:
    assert build_questions([qc(decision_key="made_up")], RECORDS)[0].decision_key is None


def test_dependent_question_brings_its_prerequisite() -> None:
    out = build_questions(
        [
            qc(
                text="Stripe or PayPal?",
                type="multiple_choice",
                options=["Stripe", "PayPal"],
                decision_key="gateway_selection",
            )
        ],
        RECORDS,
    )
    keys = [x.decision_key for x in out]
    assert keys == ["gateway_selection", "payment_model"]
    assert out[1].options == ["Online", "In person"]


def test_duplicates_removed_and_ids_continue() -> None:
    out = build_questions([qc(text="Same?"), qc(text="same?")], RECORDS, existing_ids=["Q-004"])
    assert [x.id for x in out] == ["Q-005"]


def test_fallback_questions_use_plain_templates() -> None:
    out = fallback_questions(RECORDS)
    assert len(out) == 2
    unclear, missing = out
    assert '"modern"' in unclear.text and unclear.type is QuestionType.TEXT
    assert unclear.explanation and "measurable" in unclear.explanation  # the vague-word reason
    assert unclear.suggested_answer is None  # no safe default for what the client meant
    # Missing area: beginner-friendly multiple choice with a why and a default from the YAML.
    assert "budget" in missing.text.lower()
    assert missing.type is QuestionType.MULTIPLE_CHOICE and len(missing.options) >= 2
    assert missing.explanation
    assert missing.suggested_answer in missing.options


def test_link_questions_writes_ids_back() -> None:
    qs = build_questions([qc(text="A?")], RECORDS)
    linked = link_questions(RECORDS, qs)
    assert linked[0].linked_questions == ["Q-001"]


def test_prompt_lists_only_open_items() -> None:
    prompt = build_questions_prompt(TEXT, RECORDS)
    assert "REQ-001" in prompt and "REQ-002" in prompt and "REQ-003" not in prompt
    assert "depends on: payment_model" in prompt


def test_single_value_decision_key_becomes_yes_no_question() -> None:
    cand = QuestionCandidate(
        text="Do you want online booking?",
        type=QuestionType.MULTIPLE_CHOICE,
        options=["Yes"],
        decision_area="functions_and_content",
        decision_key="booking",
    )
    [q] = build_questions([cand], [])
    assert q.type is QuestionType.YES_NO and q.options == []
