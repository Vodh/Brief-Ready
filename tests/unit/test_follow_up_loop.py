"""The follow-up loop (2026-12-12): a typed answer that is too vague to build from gets an easier
follow-up (a choice of up to four, then two, then one yes/no proposal), at most three rounds.
Code decides "too vague"; the AI may only reword the follow-up. Vague answers never confirm an
item on their own, and nothing is deleted when the answer changes.
"""

from datetime import date

import pytest

from backend.clarification_engine import e03_question_form as e03
from backend.decision_engine import e07_decisions as e07
from backend.orchestration.state_machine import analyze
from backend.shared.models.enums import QuestionState, QuestionType, Status
from backend.shared.models.question import Question
from backend.shared.models.session import ProjectSession
from tests.helpers import cand, scripted_chain

REQUEST = "We need a website for our bakery. It should launch soon and look nice."


def session(questions: list[dict[str, object]], follow_up: object = None) -> ProjectSession:
    script: dict[str, object] = {
        "extract": {
            "requirements": [
                cand(
                    text="The site should launch soon",
                    quote="It should launch soon",
                    category="deadline",
                    proposed_status="unclear",
                    decision_area="timeline",
                ),
            ]
        },
        "questions": {"questions": questions},
    }
    if follow_up is not None:
        script["followup"] = follow_up
    chain, _ = scripted_chain(script)  # type: ignore[arg-type]
    return analyze(REQUEST, chain, "s1", 5000)


LAUNCH = {
    "text": "When should the site go live?",
    "type": "text",
    "decision_area": "timeline",
    "linked_requirements": ["REQ-001"],
}
PAGES = {
    "text": "Which pages do you need?",
    "type": "multiple_choice",
    "options": ["Home and contact", "Home, menu and contact", "Home, menu, shop and contact"],
    "decision_area": "scope",
    "suggested_answer": "Home, menu and contact",
}


def q(s: ProjectSession, text: str) -> Question:
    return next(x for x in s.questions if x.text == text)


def ask(text: str, qtype: QuestionType = QuestionType.TEXT, area: str = "goal") -> Question:
    return Question(id="Q-001", text=text, type=qtype, decision_area=area)


def answered(question: Question, value: object, custom: bool = False) -> Question:
    s = ProjectSession(session_id="x", original_text="x", analysis_text="x", questions=[question])
    return e07.find_q(e07.answer(s, question.id, value, custom=custom).session, question.id)


@pytest.mark.parametrize(
    ("text", "area", "value", "vague"),
    [
        ("When should it launch?", "timeline", "soon", True),
        ("When should it launch?", "timeline", "Not sure yet, maybe summer", True),
        ("When should it launch?", "timeline", "By 1 June", False),
        ("When should it launch?", "timeline", "Roughly mid-June", False),  # hedge next to a date
        ("When should it launch?", "timeline", "Next week ideally", True),  # no date named
        ("What is your budget?", "budget_and_resources", "around $2,000", False),
        ("What is your budget?", "budget_and_resources", "cheap", True),
        ("What should visitors do?", "goal", "Order cakes for pickup", False),
        ("What should visitors do?", "goal", "idk, whatever works", True),
        ("What look do you want?", "quality_needs", "Clean and simple", False),  # taste is fine
    ],
)
def test_code_decides_when_a_typed_answer_is_too_vague(
    text: str, area: str, value: str, vague: bool
) -> None:
    got = e03.answer_gap(answered(ask(text, area=area), value))
    assert (got is not None) is vague, got


def test_picked_options_and_yes_no_are_always_specific() -> None:
    mc = Question(
        id="Q-001",
        text="How?",
        type=QuestionType.MULTIPLE_CHOICE,
        options=["Soon-ish", "Later"],
        decision_area="timeline",
    )
    assert e03.answer_gap(answered(mc, "Soon-ish")) is None
    assert e03.answer_gap(answered(mc, "maybe soon", custom=True)) is not None
    yn = Question(
        id="Q-001", text="Do you sell online?", type=QuestionType.YES_NO, decision_area="goal"
    )
    assert e03.answer_gap(answered(yn, True)) is None


def test_a_vague_answer_gets_an_easier_follow_up_and_keeps_the_item_open() -> None:
    s = session([LAUNCH])
    parent = q(s, LAUNCH["text"])  # type: ignore[arg-type]
    out = e07.answer(s, parent.id, "soon, maybe summer")
    s = out.session
    follow = [x for x in s.questions if x.parent_question_id == parent.id]
    assert len(follow) == 1
    f = follow[0]
    assert f.follow_up_round == 1 and f.type is QuestionType.MULTIPLE_CHOICE
    assert 2 <= len(f.options) <= 4
    assert all(str(date.today().year) in o or str(date.today().year + 1) in o for o in f.options)
    assert f.linked_requirements == ["REQ-001"]
    assert "maybe" in (f.explanation or "")
    # the item is not settled by a vague answer
    assert e07.find_req(s, "REQ-001").status is Status.UNCLEAR
    # answering the easier question settles it. The item reads the specific answer, not both
    # ("soon, maybe summer; June 2027"); the vague one stays recorded on its question.
    s = e07.answer(s, f.id, f.options[1]).session
    r = e07.find_req(s, "REQ-001")
    assert r.status is Status.CONFIRMED
    assert f.options[1] in r.text and "maybe" not in r.text.lower()
    assert r.text.startswith("The site should launch soon. Client answer: ")  # request wording kept
    assert e07.find_q(s, parent.id).answer.value == "soon, maybe summer"  # type: ignore[union-attr]
    assert set(r.linked_questions) >= {parent.id, f.id}  # evidence names both questions
    # undoing the follow-up's answer reopens the item; nothing was lost
    s = e07.revert(s, s.decisions[-1].id).session
    assert e07.find_req(s, "REQ-001").status is Status.UNCLEAR


def test_each_round_is_easier_and_the_loop_stops_after_three() -> None:
    s = session([PAGES])
    current = q(s, str(PAGES["text"]))
    rounds = []
    for _ in range(3):
        s = e07.answer(s, current.id, "not sure", custom=True).session
        nxt = [x for x in s.questions if x.parent_question_id == current.id and x.follow_up_round]
        assert len(nxt) == 1
        current = nxt[0]
        rounds.append(current)
    assert [r.follow_up_round for r in rounds] == [1, 2, 3]
    assert len(rounds[0].options) == 3  # the parent's own options
    assert len(rounds[1].options) == 2  # just two
    assert rounds[1].options[0] == "Home, menu and contact"  # the suggestion is kept
    assert rounds[2].type is QuestionType.YES_NO and rounds[2].proposes == "Home, menu and contact"
    # "No" to the proposal ends the loop: no fourth question
    s = e07.answer(s, rounds[2].id, False).session
    assert not [x for x in s.questions if x.parent_question_id == rounds[2].id]


def test_yes_to_a_proposal_reads_as_the_proposed_value() -> None:
    s = session([{**PAGES, "linked_requirements": ["REQ-001"]}])
    current = q(s, str(PAGES["text"]))
    for _ in range(3):
        s = e07.answer(s, current.id, "dunno", custom=True).session
        current = next(x for x in s.questions if x.parent_question_id == current.id)
    s = e07.answer(s, current.id, True).session
    assert "Home, menu and contact" in e07.find_req(s, "REQ-001").text
    assert "dunno" not in e07.find_req(s, "REQ-001").text  # the three vague answers are replaced
    assert e07.find_req(s, "REQ-001").status is Status.CONFIRMED


def test_a_clear_new_answer_removes_the_open_follow_up_and_undo_brings_it_back() -> None:
    s = session([LAUNCH])
    parent = q(s, str(LAUNCH["text"]))
    s = e07.answer(s, parent.id, "soon").session
    follow = next(x for x in s.questions if x.parent_question_id == parent.id)
    out = e07.answer(s, parent.id, "1 June 2027")
    s = out.session
    assert e07.find_q(s, follow.id).state is QuestionState.REMOVED  # kept, not deleted
    assert e07.find_req(s, "REQ-001").status is Status.CONFIRMED
    s = e07.revert(s, out.decision_id).session
    assert e07.find_q(s, follow.id).state is QuestionState.OPEN
    assert e07.find_req(s, "REQ-001").status is Status.UNCLEAR


def test_undoing_the_vague_answer_removes_its_follow_up() -> None:
    s = session([LAUNCH])
    parent = q(s, str(LAUNCH["text"]))
    out = e07.answer(s, parent.id, "soon")
    follow = next(x for x in out.session.questions if x.parent_question_id == parent.id)
    s = e07.revert(out.session, out.decision_id).session
    assert e07.find_q(s, follow.id).state is QuestionState.REMOVED


def test_the_ai_may_reword_the_follow_up_but_not_make_it_harder() -> None:
    s = session([PAGES])
    parent = q(s, str(PAGES["text"]))
    s = e07.answer(s, parent.id, "not sure", custom=True).session
    draft = next(x for x in s.questions if x.parent_question_id == parent.id)
    good = e03.FollowUpRewrite(
        text="Which of these is closest to what you need?",
        options=["Just a home page and contact", "Home, menu and contact", "Full site with shop"],
        explanation="Picking one settles the page list.",
        suggested_answer="Home, menu and contact",
        option_notes=[{"option": "Full site with shop", "note": "Most work: needs payments."}],
    )
    new = e03.apply_rewrite(draft, good)
    assert new.text == good.text and new.options == good.options
    assert new.option_notes == {"Full site with shop": "Most work: needs payments."}
    assert new.follow_up_round == 1 and new.parent_question_id == parent.id
    harder = good.model_copy(update={"options": ["A", "B", "C", "D"]})  # different size
    assert e03.apply_rewrite(draft, harder) is draft
    rambling = good.model_copy(update={"text": "word " * 30})
    assert e03.apply_rewrite(draft, rambling) is draft
    s2 = e07.reword_follow_up(s, draft, new)
    assert e07.find_q(s2, draft.id).text == good.text
    assert e07.find_q(s2, draft.id).history[-1].action == "reworded"
