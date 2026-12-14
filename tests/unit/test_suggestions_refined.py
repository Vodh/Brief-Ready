"""Refined suggestions (2026-12-12): grounded in the request's own words, with a trade-off line
per answer, better option lists, and no guesses where only the client can know the answer."""

from datetime import date

from backend.clarification_engine import e03_question_form as e03
from backend.shared.models.enums import QuestionType
from backend.shared.models.question import Question, QuestionCandidate

REQUEST = "We're a small clothing label. We'd like it ready before summer, maybe in June."


def build(**fields: object) -> Question:
    base: dict[str, object] = {"text": "Q?", "type": "text", "decision_area": "goal"}
    out = e03.build_questions(
        [QuestionCandidate.model_validate({**base, **fields})], [], (), REQUEST
    )
    assert out, "the candidate was dropped"
    return out[0]


def test_options_are_distinct_and_never_other_or_not_sure() -> None:
    q = build(
        type="multiple_choice",
        options=["Pickup only", "pickup only!", "Other", "Not sure", "Delivery", "Both", "Post"],
    )
    assert q.options == ["Pickup only", "Delivery", "Both", "Post"]


def test_trade_off_notes_are_kept_only_for_real_options() -> None:
    q = build(
        type="multiple_choice",
        options=["Pickup only", "Delivery"],
        option_notes=[
            {"option": "pickup only", "note": "No shipping, but only local customers."},
            {"option": "Drone", "note": "Invented option"},
        ],
    )
    assert q.option_notes == {"Pickup only": "No shipping, but only local customers."}


def test_a_suggestion_basis_must_be_real_words_from_the_request() -> None:
    real = build(
        type="multiple_choice",
        options=["Up to 20 products", "More than 20"],
        decision_area="scope",
        suggested_answer="Up to 20 products",
        suggestion_quote="a small clothing label",
    )
    assert real.suggestion_basis == "a small clothing label"
    invented = build(
        type="multiple_choice",
        options=["Up to 20 products", "More than 20"],
        decision_area="scope",
        suggested_answer="Up to 20 products",
        suggestion_quote="we only sell 12 shirts",
    )
    assert invented.suggestion_basis is None


def test_date_suggestions_come_from_the_request_or_not_at_all() -> None:
    q = Question(
        id="Q-001", text="When should it launch?", type=QuestionType.DATE, decision_area="timeline"
    )
    [refined] = e03.refine_suggestions(REQUEST, [q])
    assert refined.suggestion_basis == "maybe in June"
    assert refined.suggested_answer is not None
    assert refined.suggested_answer.endswith("-06-01")
    assert refined.suggested_answer > date.today().isoformat()
    [none] = e03.refine_suggestions("We sell clothes.", [q])
    assert none.suggested_answer is None


def test_no_suggestion_for_personal_facts_money_or_counts_without_a_basis() -> None:
    qs = [
        Question(
            id="Q-001",
            text="What is the shop called?",
            type=QuestionType.TEXT,
            decision_area="goal",
            suggested_answer="Crumb & Co.",
        ),
        Question(
            id="Q-002",
            text="What is your budget?",
            type=QuestionType.MULTIPLE_CHOICE,
            options=["Under ₹25,000", "₹25,000–₹1,00,000"],
            decision_area="budget_and_resources",
            suggested_answer="Under ₹25,000",
        ),
        Question(
            id="Q-003",
            text="Should prices include tax?",
            type=QuestionType.YES_NO,
            decision_area="constraints",
            suggested_answer="Yes",
        ),
    ]
    out = {q.id: q for q in e03.refine_suggestions("We sell clothes.", qs)}
    assert out["Q-001"].suggested_answer is None
    assert out["Q-002"].suggested_answer is None
    assert out["Q-003"].suggested_answer == "Yes"  # a yes/no default is not a guessed fact


def test_knowledge_files_add_trade_off_notes_where_the_ai_gave_none() -> None:
    q = Question(
        id="Q-001",
        text="How should customers pay for their orders?",
        type=QuestionType.MULTIPLE_CHOICE,
        options=["Online", "In person"],
        decision_area="functions_and_content",
        decision_key="payment_model",
    )
    [refined] = e03.refine_suggestions("We sell clothes.", [q])
    assert set(refined.option_notes) == {"Online", "In person"}
    ai = q.model_copy(update={"option_notes": {"Online": "From the AI."}})
    [kept] = e03.refine_suggestions("We sell clothes.", [ai])
    assert kept.option_notes["Online"] == "From the AI."  # the AI's line wins over the template


def test_every_standard_option_has_a_trade_off_line() -> None:
    from backend.requirement_engine.e01_extraction import load_areas

    for area in load_areas():
        assert set(area.options) <= set(area.option_notes), area.key
    for t in e03.load_project_types():
        for part in t.parts:
            keys = list(part.options) or ["Yes", "No"]
            assert set(keys) <= set(part.notes), part.key


def test_process_counts_and_non_date_when_questions_keep_their_suggestion() -> None:
    qs = [
        Question(
            id="Q-001",
            text="When should the project count as finished?",
            type=QuestionType.MULTIPLE_CHOICE,
            options=["When the site is live", "When the client signs off"],
            decision_area="definition_of_done",
            suggested_answer="When the client signs off",
        ),
        Question(
            id="Q-002",
            text="How many rounds of changes should be included?",
            type=QuestionType.MULTIPLE_CHOICE,
            options=["1 round", "2 rounds"],
            decision_area="process_revisions_and_approvals",
            suggested_answer="2 rounds",
        ),
        Question(
            id="Q-003",
            text="About how many products will the store sell at launch?",
            type=QuestionType.MULTIPLE_CHOICE,
            options=["Up to 20", "More than 20"],
            decision_area="functions_and_content",
            suggested_answer="Up to 20",
        ),
    ]
    out = {q.id: q for q in e03.refine_suggestions("We sell clothes.", qs)}
    assert out["Q-001"].suggested_answer == "When the client signs off"  # "when" is not a date
    assert out["Q-002"].suggested_answer == "2 rounds"  # a process choice, safe default
    assert out["Q-003"].suggested_answer is None  # a fact about the business: client must say


def test_money_is_in_rupees() -> None:
    """Rupees are the standard unit: AI options in another currency become the rupee ranges
    (never a conversion), and the built-in budget options are in rupees too."""
    q = build(
        text="What budget are you comfortable with?",
        type="multiple_choice",
        decision_area="budget_and_resources",
        options=["Under $500", "$500 to $2,000", "More than 2,000 USD"],
        suggested_answer="Under $500",
        option_notes=[{"option": "Under $500", "note": "A template site."}],
    )
    assert q.options == list(e03.load_answer_checks().budget_choices)
    assert all("₹" in o for o in q.options)
    assert q.suggested_answer is None and q.option_notes == {}
    rupees = build(
        type="multiple_choice",
        decision_area="budget_and_resources",
        options=["Under ₹50,000", "₹50,000 to ₹2,00,000"],
    )
    assert rupees.options == ["Under ₹50,000", "₹50,000 to ₹2,00,000"]
    cake = build(type="multiple_choice", options=["1 pound cake", "2 pound cake"])
    assert cake.options == ["1 pound cake", "2 pound cake"]  # weight, not money
    budget = next(a for a in e03.load_areas() if a.key == "budget_and_resources")
    assert all("₹" in o and "$" not in o for o in budget.options)


def test_a_typed_budget_in_lakhs_counts_as_a_number() -> None:
    q = build(text="What is your budget?", decision_area="budget_and_resources")
    assert e03.needs(q) == "number"
    assert e03._has_number("about two lakh")
