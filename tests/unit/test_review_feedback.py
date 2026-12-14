"""Fixes from a review of a generated brief (online clothing store, 2026-12-07):

1. An answer that uses the opposite of the request's wording ("modern" vs "classic") is a
   conflict to resolve, not a silent replacement. Both are kept.
2. Every Unclear or Missing item gets a question; an online store gets its standard questions.
3. The checklist lists the store parts the client agreed to; parts not agreed are listed apart,
   marked "not confirmed".
4. The brief keeps "in the request" and "sign-off" apart.
5. Requirement texts carry answers, not raw questions; each item appears once in the brief.
"""

import pytest

from backend.clarification_engine import e03_question_form as e03
from backend.decision_engine import e07_decisions as e07
from backend.decision_engine.e08_dependencies import opposite_terms
from backend.orchestration.e10_brief_generator import brief_data, render_brief
from backend.orchestration.state_machine import analyze
from backend.shared.models.enums import QuestionType, ReviewState, SourceType, Status
from backend.shared.models.question import Question
from backend.shared.models.session import ProjectSession
from tests.helpers import cand, scripted_chain

STORE = (
    "We're a small clothing label and we want an online store. "
    "The website should look modern and professional."
)


def store_session(questions: list[dict[str, object]] | None = None) -> ProjectSession:
    chain, _ = scripted_chain(
        {
            "extract": {
                "requirements": [
                    cand(
                        text="An online store",
                        quote="an online store",
                        category="deliverable",
                        decision_area="deliverables",
                    ),
                    cand(
                        text="The website should look modern and professional",
                        quote="look modern and professional",
                        category="constraint",
                        proposed_status="unclear",
                        decision_area="quality_needs",
                    ),
                ]
            },
            "questions": {
                "questions": (
                    questions
                    if questions is not None
                    else [
                        {
                            "text": "What visual style do you prefer?",
                            "type": "text",
                            "decision_area": "quality_needs",
                            "linked_requirements": ["REQ-002"],
                        }
                    ]
                )
            },
        }
    )
    return analyze(STORE, chain, "s1", 5000)


def qid(s: ProjectSession, word: str) -> str:
    return next(q.id for q in s.questions if word in q.text.lower())


def item(s: ProjectSession, rid: str) -> object:
    return next(r for r in s.requirements if r.id == rid)


# --- 1. opposite wording -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("request_text", "answer", "expected"),
    [
        ("modern and professional", "Elegant and classic", ("modern", "classic")),
        ("modern and professional", "elegant and classsic", ("modern", "classic")),  # typo
        ("modern and professional", "Playful and fun", ("professional", "playful")),
        ("modern", "Modern but with a classic touch", None),  # repeats the request: clarifies
        ("modern", "Not classic at all", None),  # negated
        ("modern", "Elegant", None),  # different, not opposite
        ("a fun site", "funny", None),  # short words: no typo matching
    ],
)
def test_opposite_terms(request_text: str, answer: str, expected: object) -> None:
    assert opposite_terms(request_text, answer) == expected


def test_opposite_answer_is_a_conflict_and_keeps_both() -> None:
    s = store_session()
    out = e07.answer(s, qid(s, "style"), "Elegant and classic", custom=True).session
    r = next(r for r in out.requirements if r.id == "REQ-002")
    assert "modern and professional" in r.text and "Elegant and classic" in r.text  # both kept
    assert "conflict" in r.flags
    [c] = [c for c in out.conflicts if not c.resolved]
    assert '"modern"' in c.description and '"classic"' in c.description
    assert all(e.item_id != "REQ-002" for e in out.lock.must_implement)  # ask, don't guess
    md = render_brief(out).markdown
    assert "## Conflicts to resolve" in md and c.id in md
    assert "Conflict: needs a decision" in md


def test_dismissing_the_conflict_lets_the_answer_stand() -> None:
    s = store_session()
    out = e07.answer(s, qid(s, "style"), "Elegant and classic", custom=True).session
    cid = next(c.id for c in out.conflicts if not c.resolved)
    out = e07.dismiss_conflict(out, cid, "The client wants a classic look").session
    assert "conflict" not in next(r for r in out.requirements if r.id == "REQ-002").flags
    assert any(e.item_id == "REQ-002" for e in out.lock.must_implement)


def test_agreeing_answer_is_no_conflict() -> None:
    s = store_session()
    out = e07.answer(s, qid(s, "style"), "Modern, lots of white space", custom=True).session
    assert all(c.resolved for c in out.conflicts)


# --- 2. coverage and project types ---------------------------------------------------------


def test_every_open_item_gets_a_question() -> None:
    s = store_session(questions=[])  # the AI asks nothing at all
    linked = {rid for q in s.questions for rid in q.linked_requirements}
    open_ids = {r.id for r in s.requirements if r.status in (Status.UNCLEAR, Status.MISSING)}
    assert open_ids and open_ids <= linked


def test_missing_item_joins_a_same_area_question() -> None:
    s = store_session()
    records = s.requirements
    scope = next(r for r in records if r.decision_area == "scope")
    q = Question(
        id="Q-900",
        text="How many pages?",
        type=QuestionType.TEXT,
        linked_requirements=["REQ-001"],
        decision_area="scope",
        source_type=SourceType.AI_SUGGESTION,
    )
    out = e03.cover_open_items([scope], [q])
    assert out[0].linked_requirements == ["REQ-001", scope.id] and len(out) == 1


def test_online_store_gets_its_standard_questions() -> None:
    s = store_session()
    keys = {q.decision_key for q in s.questions}
    assert {"shopping_cart", "delivery", "returns_policy", "order_management"} <= keys
    pay = next(q for q in s.questions if q.decision_key == "payment_model")
    assert pay.suggested_answer == "Online"  # not "In person" for an online store
    assert "online" in (pay.explanation or "").lower()


def test_type_questions_skip_topics_already_asked() -> None:
    asked = [
        Question(
            id="Q-001",
            text="Will you ship orders by courier?",
            type=QuestionType.YES_NO,
            decision_area="functions_and_content",
            source_type=SourceType.AI_SUGGESTION,
        )
    ]
    keys = {q.decision_key for q in e03.type_questions(STORE, asked, ["Q-001"])}
    assert "delivery" not in keys and "shopping_cart" in keys


def test_other_projects_get_no_store_questions() -> None:
    assert e03.detect_project_types("A website for our bakery with a menu page.") == []
    assert e03.type_questions("A website for our bakery.", []) == []


def test_yes_no_question_must_be_answerable_with_yes_or_no() -> None:
    s = store_session(
        questions=[
            {
                "text": "Who will update the content later?",
                "type": "yes_no",
                "decision_area": "responsibilities",
                "decision_key": "content_updates",
            },
            {
                "text": "Who designs the logo?",
                "type": "yes_no",
                "decision_area": "responsibilities",
            },
        ]
    )
    content = next(q for q in s.questions if q.decision_key == "content_updates")
    assert content.type is QuestionType.YES_NO and content.text.startswith("Will you")
    logo = next(q for q in s.questions if "logo" in q.text)
    assert logo.type is QuestionType.TEXT


# --- 3. checklist ---------------------------------------------------------------------------


def test_checklist_lists_agreed_parts_and_marks_the_rest_unconfirmed() -> None:
    s = store_session()
    cart = next(q.id for q in s.questions if q.decision_key == "shopping_cart")
    stock = next(q.id for q in s.questions if q.decision_key == "stock_tracking")
    delivery = next(q.id for q in s.questions if q.decision_key == "delivery")
    s = e07.answer(s, cart, True).session
    s = e07.answer(s, stock, False).session
    s = e07.answer(s, delivery, "Pickup only").session
    data = brief_data(s)
    assert f"Shopping cart and checkout (client answer to {cart})" in data["checklist"]
    assert any(x.startswith("Delivery options: Pickup only") for x in data["checklist"])
    assert any(x.startswith("Stock tracking") for x in data["not_included"])
    unconfirmed = {p["label"] for p in data["to_confirm"]}
    assert "Order management (see new orders and update their status)" in unconfirmed
    assert not any("Shopping cart" in label for label in unconfirmed)
    md = render_brief(s).markdown
    assert "### Usually part of an online store: not confirmed yet" in md
    assert "### Not included (the client said no)" in md


# --- 4. status vs sign-off ------------------------------------------------------------------


def test_brief_keeps_request_status_and_sign_off_apart() -> None:
    s = store_session()
    rows = {r["id"]: r for r in brief_data(s)["requirements"]}
    assert rows["REQ-001"]["stage"] == "Stated in the request"
    assert rows["REQ-001"]["sign_off"] == "Not signed off yet"
    s = e07.decide(s, "REQ-001", e07.A.APPROVE).session
    assert brief_data(s)["requirements"][0]["sign_off"] == "Approved"
    md = render_brief(s).markdown
    assert "| In the request | Sign-off |" in md and "awaiting approval" not in md


# --- 5. presentation ------------------------------------------------------------------------


def test_answered_items_read_as_answers_not_questions() -> None:
    s = store_session()
    budget = next(
        q
        for q in s.questions
        if any(
            item(s, i).decision_area == "budget_and_resources"  # type: ignore[attr-defined]
            for i in q.linked_requirements
        )
    )
    s = e07.answer(s, budget.id, "  under   $2,000 ", custom=True).session
    r = next(r for r in s.requirements if budget.id in r.linked_questions)
    assert r.text == "Budget & resources: Under $2,000."
    assert budget.text not in r.text  # no raw question in the requirement
    assert r.review_state is ReviewState.APPROVED


def test_each_requirement_appears_once_and_gaps_stay_listed() -> None:
    s = store_session()
    md = render_brief(s).markdown
    assert "## Evidence table" not in md and "## Confirmed requirements" not in md
    body = md.split("## Requirements", 1)[1].split("## Decisions", 1)[0]
    assert body.count("| REQ-001 |") == 1
    # remove every question linked to an open item: the item is still listed as a question
    scope = next(r for r in s.requirements if r.decision_area == "scope")
    for q in [q for q in s.questions if scope.id in q.linked_requirements]:
        s = e07.remove_question(s, q.id).session
    data = brief_data(s)
    assert any(u["id"] == scope.id for u in data["unasked"])
    assert "still missing" in render_brief(s).markdown


def test_past_dates_are_never_suggested() -> None:
    s = store_session(
        questions=[
            {
                "text": "When should it launch?",
                "type": "date",
                "decision_area": "timeline",
                "suggested_answer": "2024-06-01",
            },
            {
                "text": "When is the soft launch?",
                "type": "date",
                "decision_area": "timeline",
                "suggested_answer": "2999-06-01",
                "suggestion_quote": "a small clothing label",  # words that are in the request
            },
            {
                "text": "When is the press preview?",
                "type": "date",
                "decision_area": "timeline",
                "suggested_answer": "2999-06-01",  # a future date, but nothing in the request
            },
        ]
    )
    launch = next(q for q in s.questions if q.text == "When should it launch?")
    soft = next(q for q in s.questions if "soft" in q.text)
    preview = next(q for q in s.questions if "preview" in q.text)
    assert launch.suggested_answer is None and soft.suggested_answer == "2999-06-01"
    assert soft.suggestion_basis == "a small clothing label"
    assert preview.suggested_answer is None  # dates are the client's to say, not ours to guess


def test_a_part_asked_by_the_ai_counts_as_asked() -> None:
    s = store_session(
        questions=[
            {
                "text": "Will you ship orders by courier or offer pickup?",
                "type": "text",
                "decision_area": "functions_and_content",
            }
        ]
    )
    asked = next(q for q in s.questions if "courier" in q.text)
    assert not any(q.decision_key == "delivery" for q in s.questions)  # not asked twice
    parts = {p["label"]: p["where"] for p in brief_data(s)["to_confirm"]}
    assert parts["Delivery options"] == f"ask {asked.id}"
    s = e07.answer(s, asked.id, "Courier only", custom=True).session
    assert (
        f"Delivery options: Courier only (client answer to {asked.id})"
        in brief_data(s)["checklist"]
    )


def test_a_deliverables_question_is_not_a_delivery_question() -> None:
    s = store_session(
        questions=[
            {
                "text": "What should we deliver at the end of the project?",
                "type": "text",
                "decision_area": "deliverables",
            }
        ]
    )
    delivery = next(q for q in s.questions if q.decision_key == "delivery")  # still asked
    parts = {p["label"]: p["where"] for p in brief_data(s)["to_confirm"]}
    assert parts["Delivery options"] == f"ask {delivery.id}"


@pytest.mark.parametrize(
    "text",
    [
        "How much will you pay for this project?",
        "Do you have stock photos?",
        "What size should the first version be?",
        "Do you want more return visitors?",
    ],
)
def test_unrelated_questions_do_not_cover_store_parts(text: str) -> None:
    asked = [
        Question(
            id="Q-001",
            text=text,
            type=QuestionType.TEXT,
            decision_area="goal",
            source_type=SourceType.AI_SUGGESTION,
        )
    ]
    added = {q.decision_key for q in e03.type_questions(STORE, asked, ["Q-001"])}
    assert {"payment_model", "stock_tracking", "product_variants", "returns_policy"} <= added


# --- second pass on the same review (2026-12-08) -------------------------------------------


def test_open_conflict_is_listed_as_a_remaining_question() -> None:
    s = store_session()
    for q in list(s.questions):
        if q.state.value == "open":
            s = e07.answer(s, q.id, "Not sure", not_decided=True).session
    s = e07.answer(s, qid(s, "style"), "Elegant and classic", custom=True).session
    md = render_brief(s).markdown
    remaining = md.split("## Remaining questions for the client", 1)[1].split("## Semantic Lock")[0]
    assert "Settle CNF-" in remaining and "- None" not in remaining


def test_no_remaining_questions_only_when_nothing_is_open() -> None:
    s = store_session()
    for q in list(s.questions):
        if q.state.value == "open":
            value: object = True if q.type is QuestionType.YES_NO else (q.options or ["Yes"])[0]
            s = e07.answer(s, q.id, value).session
    md = render_brief(s).markdown
    assert not [c for c in s.conflicts if not c.resolved]
    remaining = md.split("## Remaining questions for the client", 1)[1].split("## Semantic Lock")[0]
    assert remaining.strip() == "- None"
    assert "nothing left to settle" in md


def test_answers_are_not_repeated_in_the_decisions_section() -> None:
    s = store_session()
    cart = next(q.id for q in s.questions if q.decision_key == "shopping_cart")
    s = e07.answer(s, cart, True).session  # shown in the checklist
    s = e07.answer(s, qid(s, "style"), "Clean and simple", custom=True).session  # in REQ-002
    data = brief_data(s)
    assert {d["id"] for d in data["decisions"]} >= {cart}  # JSON keeps every answer
    assert data["other_decisions"] == []
    md = render_brief(s).markdown
    decisions = md.split("## Decisions made with the client", 1)[1].split("## Phased plan")[0]
    assert "All 2 client answers are shown" in decisions
    assert "(s)" not in decisions
    body = md.split("## Semantic Lock")[0]  # the lock names each item it binds, by design
    assert body.count("Clean and simple") == 1  # once, in the Requirements table


def test_brief_drops_input_hints_from_question_text() -> None:
    s = store_session(
        [
            {
                "text": "When should it launch? (YYYY-MM-DD)",
                "type": "date",
                "decision_area": "timeline",
                "linked_requirements": [],
            },
            {
                "text": "What does done mean? (e.g., site live and orders working)",
                "type": "text",
                "decision_area": "definition_of_done",
                "linked_requirements": [],
            },
        ]
    )
    md = render_brief(s).markdown
    assert "When should it launch?" in md and "YYYY-MM-DD)" not in md
    assert "What does done mean?" in md and "e.g., site live" not in md


def test_summary_rows_do_not_repeat_their_topic() -> None:
    s = store_session()
    budget = next(q for q in s.questions if q.decision_area == "budget_and_resources")
    s = e07.answer(s, budget.id, budget.options[0]).session
    data = brief_data(s)
    assert data["fields"]["Budget & resources"] == budget.options[0]


def test_summary_deliverables_points_to_agreed_store_parts() -> None:
    s = store_session()
    cart = next(q.id for q in s.questions if q.decision_key == "shopping_cart")
    s = e07.answer(s, cart, True).session
    row = brief_data(s)["fields"]["Deliverables"]
    assert row.endswith("; 1 more part agreed with the client (see Deliverables checklist)")
    # with nothing else in the row, "more" would point at nothing
    bare = s.model_copy(
        update={"requirements": [r for r in s.requirements if r.decision_area != "deliverables"]}
    )
    row = brief_data(bare)["fields"]["Deliverables"]
    assert row == "1 part agreed with the client (see Deliverables checklist)"


def test_decisions_note_reads_well_for_a_single_answer() -> None:
    s = store_session()
    s = e07.answer(s, qid(s, "style"), "Clean and simple", custom=True).session
    md = render_brief(s).markdown
    decisions = md.split("## Decisions made with the client", 1)[1].split("## Phased plan")[0]
    assert (
        "The client's answer is shown in the Requirements table, so it is not repeated here."
        in decisions
    )


def test_template_options_name_who_acts() -> None:
    from backend.requirement_engine.e01_extraction import load_areas

    for area in load_areas():
        for option in area.options:
            words = option.lower().replace(",", " ").split()
            assert not {"i", "we", "you", "your"} & set(words), (area.key, option)


def test_typo_hint_points_at_the_answer_but_never_changes_it() -> None:
    s = store_session()
    s = e07.answer(s, qid(s, "style"), "Elegant and clasic", custom=True).session
    data = brief_data(s)
    assert {"question_id": qid(s, "style"), "word": "clasic", "suggestion": "classic"} in data[
        "typo_hints"
    ]
    assert "Elegant and clasic" in render_brief(s).markdown  # the client's words, as typed


@pytest.mark.parametrize("answer", ["Elegant shirts and dresses", "Classic", "Bold colours"])
def test_known_words_and_plurals_are_not_typos(answer: str) -> None:
    s = store_session()
    s = e07.answer(s, qid(s, "style"), answer, custom=True).session
    assert brief_data(s)["typo_hints"] == []


def test_an_answer_listed_as_a_store_part_is_not_repeated_in_the_checklist() -> None:
    """Live review (2026-12-12): "Payment model: Online" and "Payment: Online (client answer to
    Q-002)" both appeared. The AI's payment question settled a Missing item and the store's
    payment part; the checklist keeps one line, the Requirements table still shows the item."""
    chain, _ = scripted_chain(
        {
            "extract": {
                "requirements": [
                    cand(
                        text="An online store",
                        quote="an online store",
                        category="deliverable",
                        decision_area="deliverables",
                    ),
                    cand(
                        text="Determine the payment methods for online purchases.",
                        quote=None,
                        category="feature",
                        proposed_status="missing",
                        decision_area="functions_and_content",
                    ),
                ]
            },
            "questions": {
                "questions": [
                    {
                        "text": "How should customers pay for their purchases?",
                        "type": "multiple_choice",
                        "options": ["Online", "In person"],
                        "decision_area": "functions_and_content",
                        "decision_key": "payment_model",
                        "linked_requirements": ["REQ-002"],
                    }
                ]
            },
        }
    )
    s = analyze(STORE, chain, "s1", 5000)
    pay = next(q for q in s.questions if q.decision_key == "payment_model")
    s = e07.answer(s, pay.id, "Online").session
    data = brief_data(s)
    assert [x for x in data["checklist"] if "Online" in x] == [
        f"Payment: Online (client answer to {pay.id})"
    ]
    assert any(r["id"] == "REQ-002" and "Online" in r["text"] for r in data["requirements"])
