"""E07: decisions, answers, reversibility and the derived state after every action."""

import pytest

from backend.decision_engine import e07_decisions as e07
from backend.orchestration.state_machine import after_human_change, analyze, blockers
from backend.requirement_engine import e04_ranking as e04
from backend.shared.models.enums import (
    DecisionAction,
    QuestionState,
    QuestionType,
    ReviewState,
    SourceType,
)
from backend.shared.models.enums import Status as St
from backend.shared.models.question import Question
from backend.shared.models.requirement import RequirementRecord
from backend.shared.models.session import ProjectSession
from tests.helpers import SAMPLE_TEXT, fixture_chain

A = DecisionAction
QS = QuestionState

# Sample session (saved Gemini responses). Tests look items up by decision key or quote, never by
# hard-coded id, so re-recording the fixture does not break them.


@pytest.fixture(scope="module")
def base() -> ProjectSession:
    return analyze(SAMPLE_TEXT, fixture_chain(), "s1", 5000)


def req(s: ProjectSession, rid: str) -> RequirementRecord:
    return next(r for r in s.requirements if r.id == rid)


def q(s: ProjectSession, qid: str) -> Question:
    return next(x for x in s.questions if x.id == qid)


def key(s: ProjectSession, decision_key: str) -> str:
    """Id of the question for a dependency-map decision (e.g. payment_model)."""
    return next(x.id for x in s.questions if x.decision_key == decision_key)


def quoted(s: ProjectSession, quote: str) -> str:
    return next(r.id for r in s.requirements if r.quote and quote in r.quote)


def missing(s: ProjectSession) -> str:
    return next(r.id for r in s.requirements if r.status is St.MISSING)


def next_q(s: ProjectSession) -> str:
    return f"Q-{len(s.questions) + 1:03d}"


# --- requirement decisions ---


def test_approve_confirmed_item_records_decision_and_history(base: ProjectSession) -> None:
    menu = quoted(base, "menu page")
    out = e07.decide(base, menu, A.APPROVE, note="ok")
    r = req(out.session, menu)
    assert r.review_state is ReviewState.APPROVED
    assert r.history[-1].action == "approve" and r.history[-1].note == "ok"
    d = out.session.decisions[-1]
    assert (d.id, d.action, d.target_id, d.source_type) == (
        out.decision_id,
        A.APPROVE,
        menu,
        SourceType.USER_EDIT,
    )
    assert out.session.lock is not None
    assert any(e.item_id == menu for e in out.session.lock.must_implement)


def test_approving_vague_item_confirms_the_clients_wording(base: ProjectSession) -> None:
    rid = quoted(base, "modern website")
    r = req(e07.decide(base, rid, A.APPROVE).session, rid)
    assert r.status is St.CONFIRMED and r.quote == "modern website"


def test_cannot_approve_without_evidence(base: ProjectSession) -> None:
    with pytest.raises(e07.NotAllowed, match="no evidence"):
        e07.decide(base, missing(base), A.APPROVE)


def test_cannot_approve_side_of_open_conflict(base: ProjectSession) -> None:
    conflict = base.conflicts[0]
    with pytest.raises(e07.NotAllowed, match=conflict.id):
        e07.decide(base, conflict.item_ids[0], A.APPROVE)


def test_rejecting_one_side_settles_the_conflict(base: ProjectSession) -> None:
    first, second = base.conflicts[0].item_ids
    out = e07.decide(base, first, A.REJECT)
    assert out.session.conflicts[0].resolved
    assert out.session.conflicts[0].resolution_decision_id == out.decision_id
    assert "conflict" not in req(out.session, second).flags
    assert out.session.lock is not None
    assert any(e.item_id == first for e in out.session.lock.must_not_implement)


def test_defer_and_double_action_refused(base: ProjectSession) -> None:
    rid = quoted(base, "blog")
    s = e07.decide(base, rid, A.DEFER).session
    assert req(s, rid).review_state is ReviewState.DEFERRED
    with pytest.raises(e07.NotAllowed):
        e07.decide(s, rid, A.DEFER)


def test_unknown_target(base: ProjectSession) -> None:
    with pytest.raises(e07.UnknownTarget):
        e07.decide(base, "REQ-999", A.APPROVE)


# --- edit + re-validation (E02) ---


def test_edit_with_fabricated_quote_is_refused(base: ProjectSession) -> None:
    with pytest.raises(e07.InvalidChange, match="not in the original request"):
        e07.decide(
            base, missing(base), A.EDIT, changes=e07.RequirementChanges(quote="budget is $5,000")
        )


def test_edit_quote_is_relocated_to_exact_original_slice(base: ProjectSession) -> None:
    menu = quoted(base, "menu page")
    changes = e07.RequirementChanges(quote="A   MENU PAGE")  # case/space-tolerant locate only
    r = req(e07.decide(base, menu, A.EDIT, changes=changes).session, menu)
    assert r.quote == "a menu page" and r.span is not None
    assert SAMPLE_TEXT[r.span[0] : r.span[1]] == "a menu page"
    assert r.review_state is ReviewState.PENDING


def test_edit_text_marks_user_edit_and_needs_approval_again(base: ProjectSession) -> None:
    menu = quoted(base, "menu page")
    s = e07.decide(base, menu, A.APPROVE).session
    changes = e07.RequirementChanges(text="A menu page with prices")
    r = req(e07.decide(s, menu, A.EDIT, changes=changes).session, menu)
    assert r.source_type is SourceType.USER_EDIT and r.review_state is ReviewState.PENDING
    assert r.status is St.CONFIRMED  # evidence (the quote) is unchanged


def test_removing_the_quote_removes_confirmed(base: ProjectSession) -> None:
    menu = quoted(base, "menu page")
    changes = e07.RequirementChanges(quote="")
    r = req(e07.decide(base, menu, A.EDIT, changes=changes).session, menu)
    assert r.status is St.UNCLEAR and r.quote is None


def test_adding_quote_to_missing_item_makes_it_unclear_not_confirmed(base: ProjectSession) -> None:
    rid = missing(base)
    changes = e07.RequirementChanges(quote="Our nephew will send the photos.")
    r = req(e07.decide(base, rid, A.EDIT, changes=changes).session, rid)
    assert r.status is St.UNCLEAR and r.review_state is ReviewState.PENDING


def test_edit_with_vague_quote_stays_unclear(base: ProjectSession) -> None:
    menu = quoted(base, "menu page")
    changes = e07.RequirementChanges(quote="modern website")
    r = req(e07.decide(base, menu, A.EDIT, changes=changes).session, menu)
    assert r.status is St.UNCLEAR and "vague" in r.flags


def test_empty_edit_refused(base: ProjectSession) -> None:
    with pytest.raises(e07.InvalidChange):
        e07.decide(base, quoted(base, "menu page"), A.EDIT, changes=e07.RequirementChanges())


# --- answers ---


def test_pay_in_person_hides_gateway_question_with_reason(base: ProjectSession) -> None:
    pay, gateway = key(base, "payment_model"), key(base, "gateway_selection")
    s = e07.answer(base, pay, "in person").session  # case-insensitive option match
    answer = q(s, pay).answer
    assert answer is not None and answer.value == "In person"
    hidden = q(s, gateway)
    assert hidden.state is QS.HIDDEN and pay in (hidden.hidden_reason or "")
    assert gateway not in [x.id for x in e04.queue(s.questions)]
    assert len(s.questions) == len(base.questions)  # nothing deleted


def test_answer_confirms_linked_item_as_client_answer(base: ProjectSession) -> None:
    pay = key(base, "payment_model")
    s = e07.answer(base, pay, "In person").session
    r = req(s, q(base, pay).linked_requirements[0])
    assert r.status is St.CONFIRMED and r.source_type is SourceType.CLIENT_ANSWER
    assert r.review_state is ReviewState.APPROVED and "In person" in r.text
    assert r.history[-1].action == "confirmed_by_answer"


def test_switching_answer_unhides_and_flags_dependents(base: ProjectSession) -> None:
    pay, gateway = key(base, "payment_model"), key(base, "gateway_selection")
    item = q(base, pay).linked_requirements[0]
    assert item in q(base, gateway).linked_requirements
    s = e07.answer(base, pay, "Online").session
    assert q(s, gateway).state is QS.OPEN
    s = e07.answer(s, gateway, q(s, gateway).options[0]).session
    assert req(s, item).status is St.CONFIRMED
    s = e07.answer(s, pay, "In person").session
    assert q(s, gateway).state is QS.HIDDEN and q(s, gateway).answer is not None  # kept
    r = req(s, item)
    assert "impact_review" in r.flags and r.review_state is ReviewState.REVIEW_NEEDED
    assert q(s, gateway).options[0] not in r.text and "In person" in r.text
    assert any(item in b for b in blockers(s))
    approved = req(e07.decide(s, item, A.APPROVE).session, item)
    assert "impact_review" not in approved.flags


def test_not_decided_keeps_question_in_queue_and_item_open(base: ProjectSession) -> None:
    budget = key(base, "budget")
    s = e07.answer(base, budget, None, not_decided=True).session
    assert q(s, budget).state is QS.DEFERRED
    assert budget in [x.id for x in e04.queue(s.questions, size=50)]
    assert req(s, q(base, budget).linked_requirements[0]).status is St.MISSING


def test_answer_settles_conflict_for_both_sides(base: ProjectSession) -> None:
    launch = key(base, "launch_date")
    s = e07.answer(base, launch, "March 10").session
    assert s.conflicts[0].resolved
    for rid in base.conflicts[0].item_ids:
        r = req(s, rid)
        assert r.status is St.CONFIRMED and "March 10" in r.text and "conflict" not in r.flags


def test_answer_type_is_checked(base: ProjectSession) -> None:
    pay, gateway = key(base, "payment_model"), key(base, "gateway_selection")
    with pytest.raises(e07.InvalidChange):
        e07.answer(base, pay, "Cash on Tuesdays")  # not an option, not custom
    draft = e07.QuestionDraft(
        text="Go-live date?", type=QuestionType.DATE, decision_area="timeline"
    )
    s = e07.add_question(base, draft).session
    with pytest.raises(e07.InvalidChange):
        e07.answer(s, next_q(base), "next spring")  # date question
    s = e07.answer(base, pay, "Cash on Tuesdays", custom=True).session
    assert q(s, gateway).state is QS.OPEN  # custom value: unknown stays unknown, hide nothing


def test_same_answer_twice_refused(base: ProjectSession) -> None:
    pay = key(base, "payment_model")
    s = e07.answer(base, pay, "Online").session
    with pytest.raises(e07.NotAllowed):
        e07.answer(s, pay, "online")


def test_hidden_question_cannot_be_answered(base: ProjectSession) -> None:
    pay, gateway = key(base, "payment_model"), key(base, "gateway_selection")
    s = e07.answer(base, pay, "In person").session
    with pytest.raises(e07.NotAllowed, match="hidden"):
        e07.answer(s, gateway, q(s, gateway).options[0])


# --- reversibility ---


def test_revert_answer_restores_everything_and_keeps_history(base: ProjectSession) -> None:
    pay, gateway = key(base, "payment_model"), key(base, "gateway_selection")
    item = q(base, pay).linked_requirements[0]
    out = e07.answer(base, pay, "In person")
    s = e07.revert(out.session, out.decision_id).session
    assert q(s, pay).state is QS.OPEN and q(s, pay).answer is None
    assert q(s, gateway).state is QS.OPEN
    r = req(s, item)
    assert r.status is St.MISSING and r.text == req(base, item).text
    assert [e.action for e in r.history][-2:] == ["confirmed_by_answer", "unconfirmed"]
    assert s.decisions[-1].reverts == out.decision_id
    with pytest.raises(e07.NotAllowed, match="already reverted"):
        e07.revert(s, out.decision_id)


def test_revert_requires_latest_first(base: ProjectSession) -> None:
    menu = quoted(base, "menu page")
    first = e07.decide(base, menu, A.APPROVE)
    second = e07.decide(first.session, menu, A.REJECT)
    with pytest.raises(e07.NotAllowed, match=second.decision_id):
        e07.revert(second.session, first.decision_id)
    s = e07.revert(second.session, second.decision_id).session
    assert req(s, menu).review_state is ReviewState.APPROVED
    s = e07.revert(s, first.decision_id).session
    assert req(s, menu).review_state is ReviewState.PENDING


def test_revert_of_a_revert_refused(base: ProjectSession) -> None:
    out = e07.decide(base, quoted(base, "menu page"), A.APPROVE)
    back = e07.revert(out.session, out.decision_id)
    with pytest.raises(e07.NotAllowed):
        e07.revert(back.session, back.decision_id)


# --- question management ---


def test_add_edit_defer_remove_question(base: ProjectSession) -> None:
    menu, new_id = quoted(base, "menu page"), next_q(base)
    draft = e07.QuestionDraft(
        text="Do you need gluten-free labels?",
        type=QuestionType.YES_NO,
        linked_requirements=[menu],
    )
    out = e07.add_question(base, draft)
    assert q(out.session, new_id).source_type is SourceType.USER_EDIT
    assert new_id in req(out.session, menu).linked_questions
    s = e07.edit_question(out.session, new_id, e07.QuestionChanges(text="Gluten-free labels?"))
    s2 = e07.defer_question(s.session, new_id).session
    assert q(s2, new_id).state is QS.DEFERRED
    s3 = e07.remove_question(s2, new_id).session
    assert q(s3, new_id).state is QS.REMOVED  # kept, not deleted
    restored = e07.revert(s3, s3.decisions[-1].id).session
    assert q(restored, new_id).state is QS.DEFERRED


def test_yes_no_answer_coerced(base: ProjectSession) -> None:
    draft = e07.QuestionDraft(text="Gluten-free?", type=QuestionType.YES_NO, decision_area="scope")
    s = e07.add_question(base, draft).session
    s = e07.answer(s, next_q(base), "yes").session
    answer = q(s, next_q(base)).answer
    assert answer is not None and answer.value is True


def test_answered_question_type_cannot_change(base: ProjectSession) -> None:
    pay = key(base, "payment_model")
    s = e07.answer(base, pay, "Online").session
    with pytest.raises(e07.NotAllowed):
        e07.edit_question(s, pay, e07.QuestionChanges(type=QuestionType.TEXT))


def test_new_open_question_on_answered_item_reopens_it(base: ProjectSession) -> None:
    pay = key(base, "payment_model")
    item = q(base, pay).linked_requirements[0]
    s = e07.answer(base, pay, "In person").session
    draft = e07.QuestionDraft(text="Cash or card at pickup?", linked_requirements=[item])
    s = e07.add_question(s, draft).session
    assert req(s, item).status is St.MISSING  # not every linked question is answered


def test_add_question_with_unknown_link_refused(base: ProjectSession) -> None:
    with pytest.raises(e07.InvalidChange):
        e07.add_question(base, e07.QuestionDraft(text="?", linked_requirements=["REQ-999"]))


# --- follow-ups come only from recorded answers ---


def _ordering_session() -> ProjectSession:
    text = "We sell cakes."
    s = ProjectSession(
        session_id="f",
        original_text=text,
        analysis_text=text,
        requirements=[
            RequirementRecord(
                id="REQ-001",
                text="Sell cakes",
                category="feature",
                status=St.CONFIRMED,
                source_type=SourceType.CLIENT_QUOTE,
                quote="sell cakes",
                span=(3, 13),
                decision_area="functions_and_content",
            )
        ],
        questions=[
            Question(
                id="Q-001",
                text="Should customers order online?",
                type=QuestionType.MULTIPLE_CHOICE,
                options=["Online", "In store only"],
                decision_area="functions_and_content",
                decision_key="ordering",
            )
        ],
    )
    return e07.refresh(s)


def test_answer_adds_follow_up_and_revert_removes_it() -> None:
    out = e07.answer(_ordering_session(), "Q-001", "Online")
    follow = q(out.session, "Q-002")
    assert follow.decision_key == "payment_model" and follow.parent_question_id == "Q-001"
    assert follow.options == ["Online", "In person"]
    back = e07.revert(out.session, out.decision_id).session
    assert q(back, "Q-002").state is QS.REMOVED


def test_no_follow_up_for_value_without_dependents() -> None:
    s = e07.answer(_ordering_session(), "Q-001", "In store only").session
    assert [x.id for x in s.questions] == ["Q-001"]


# --- orchestrator after a human change ---


def test_after_human_change_locks_only_when_nothing_blocks(base: ProjectSession) -> None:
    assert after_human_change(base).state.value == "HUMAN_REVIEW"
    s = base
    for r in base.requirements:
        if r.review_state is ReviewState.PENDING:
            s = e07.decide(s, r.id, A.REJECT).session
    for x in base.questions:
        if q(s, x.id).state is QS.OPEN:
            s = e07.remove_question(s, x.id).session
    done = after_human_change(s)
    assert blockers(done) == [] and done.state.value == "EXPORT"
