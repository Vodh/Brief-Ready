"""E05 Parallel Reality: readings are AI suggestions until a person chooses one (reversible)."""

import pytest

from backend.decision_engine import e05_parallel_reality as e05
from backend.decision_engine import e07_decisions as e07
from backend.orchestration.e10_brief_generator import render_brief
from backend.orchestration.state_machine import analyze
from backend.shared.models.enums import QuestionState, ReviewState, SourceType
from backend.shared.models.enums import Status as St
from backend.shared.models.requirement import RequirementRecord
from backend.shared.models.session import ProjectSession
from tests.helpers import SAMPLE_TEXT, fixture_chain, scripted_chain

READINGS = {
    "readings": [
        {
            "label": "Instant confirmation",
            "description": "Orders are confirmed at once.",
            "consequences": ["Needs stock tracking."],
            "follow_up": "Do you track stock?",
        },
        {
            "label": "Approval-based request",
            "description": "The bakery approves each order.",
            "consequences": ["Customers wait for a reply."],
            "follow_up": None,
        },
    ]
}


@pytest.fixture(scope="module")
def base() -> ProjectSession:
    return analyze(SAMPLE_TEXT, fixture_chain(), "s1", 5000)


def quoted(s: ProjectSession, quote: str) -> RequirementRecord:
    return next(r for r in s.requirements if r.quote and quote in r.quote)


def test_saved_readings_for_place_orders_online(base: ProjectSession) -> None:
    rid = quoted(base, "place orders online").id
    s = e05.interpret(fixture_chain(), base, rid)
    [i] = s.interpretations
    assert i.requirement_id == rid and 2 <= len(i.options) <= 3
    assert i.chosen_option_id is None and i.source_type is SourceType.AI_SUGGESTION
    assert s.used_saved_responses and s.prompt_versions["interpretations"] == "interpretations_v2"
    assert quoted(s, "place orders online") == quoted(base, "place orders online")  # untouched


def test_existing_readings_are_reused_without_a_call(base: ProjectSession) -> None:
    rid = quoted(base, "modern").id
    chain, provider = scripted_chain({"interpretations": READINGS})
    s = e05.interpret(chain, base, rid)
    assert e05.interpret(chain, s, rid) is s
    assert provider.tasks() == ["interpretations"]
    assert provider.calls[0].fixture_key == rid


def test_missing_items_have_no_words_to_read(base: ProjectSession) -> None:
    rid = next(r.id for r in base.requirements if r.status is St.MISSING)
    with pytest.raises(e07.NotAllowed, match="no quote"):
        e05.interpret(scripted_chain({})[0], base, rid)


def test_fewer_than_two_distinct_readings_is_refused(base: ProjectSession) -> None:
    same = {"readings": [READINGS["readings"][0], READINGS["readings"][0]]}
    with pytest.raises(e05.ReadingsUnavailable):
        e05.interpret(scripted_chain({"interpretations": same})[0], base, quoted(base, "modern").id)


def test_choice_updates_item_adds_follow_up_and_locks(base: ProjectSession) -> None:
    rid = quoted(base, "place orders online").id
    s = e05.interpret(scripted_chain({"interpretations": READINGS})[0], base, rid)
    out = e05.choose(s, rid, "A")
    r = quoted(out.session, "place orders online")
    assert r.status is St.CONFIRMED and r.review_state is ReviewState.APPROVED
    assert r.source_type is SourceType.USER_EDIT and "Instant confirmation" in r.text
    assert r.quote == "place orders online"  # the client's words stay as evidence
    [i] = out.session.interpretations
    assert i.chosen_option_id == "A" and i.source_type is SourceType.USER_EDIT
    [follow] = [q for q in out.session.questions if q.text == "Do you track stock?"]
    assert follow.linked_requirements == [rid] and follow.state is QuestionState.OPEN
    assert out.session.lock is not None
    assert any(e.item_id == rid for e in out.session.lock.must_implement)
    assert "Instant confirmation" in render_brief(out.session).markdown
    with pytest.raises(e07.NotAllowed, match="Undo"):
        e05.choose(out.session, rid, "B")


def test_undo_choice_restores_item_and_keeps_follow_up_in_history(base: ProjectSession) -> None:
    rid = quoted(base, "place orders online").id
    s = e05.interpret(scripted_chain({"interpretations": READINGS})[0], base, rid)
    out = e05.choose(s, rid, "A")
    back = e07.revert(out.session, out.decision_id).session
    r, before = quoted(back, "place orders online"), quoted(s, "place orders online")
    assert (r.text, r.status, r.review_state) == (before.text, before.status, before.review_state)
    assert back.interpretations[0].chosen_option_id is None
    follow = next(q for q in back.questions if q.text == "Do you track stock?")
    assert follow.state is QuestionState.REMOVED  # kept, not deleted
    assert e05.choose(back, rid, "B").session  # a new choice is possible again


def test_item_in_open_conflict_cannot_take_a_reading(base: ProjectSession) -> None:
    rid = base.conflicts[0].item_ids[0]
    s = e05.interpret(scripted_chain({"interpretations": READINGS})[0], base, rid)
    with pytest.raises(e07.NotAllowed):
        e05.choose(s, rid, "A")


def test_unknown_option_is_refused(base: ProjectSession) -> None:
    rid = quoted(base, "modern").id
    s = e05.interpret(scripted_chain({"interpretations": READINGS})[0], base, rid)
    with pytest.raises(e07.UnknownTarget):
        e05.choose(s, rid, "C")
