"""E06 scenarios: the curated bank comes first; a chosen response becomes a business rule."""

import pytest

from backend.decision_engine import e06_scenarios as e06
from backend.decision_engine import e07_decisions as e07
from backend.orchestration.e10_brief_generator import render_brief
from backend.orchestration.state_machine import analyze
from backend.shared.llm.base import ProviderUnavailable
from backend.shared.models.enums import QuestionState, SourceType
from backend.shared.models.scenario import Scenario
from backend.shared.models.session import ProjectSession
from tests.helpers import SAMPLE_TEXT, fixture_chain, scripted_chain


@pytest.fixture(scope="module")
def base() -> ProjectSession:
    return analyze(SAMPLE_TEXT, fixture_chain(), "s1", 5000)


@pytest.fixture(scope="module")
def offered(base: ProjectSession) -> ProjectSession:
    return e06.offer(fixture_chain(), base)


def last_cake(s: ProjectSession) -> Scenario:
    return next(x for x in s.scenarios if x.bank_key == "last_item_two_customers")


def test_bank_matching_uses_trigger_words() -> None:
    keys = [b.key for b in e06.match_bank("Customers can place orders online and pay by card.")]
    assert "last_item_two_customers" in keys and "payment_fails" in keys and len(keys) <= 3
    assert e06.match_bank("Hello there.") == []


def test_offer_keeps_bank_responses_and_rewords_situation(offered: ProjectSession) -> None:
    bank = {b.key: b for b in e06.load_bank()}
    for s in offered.scenarios:
        assert s.source_type is SourceType.AI_SUGGESTION and s.chosen_response_id is None
        if s.origin == "bank":
            assert s.bank_key is not None and s.responses == list(bank[s.bank_key].responses)
    cake = last_cake(offered)
    assert "cake" in cake.situation  # reworded for this client by the saved AI response
    orders = next(r.id for r in offered.requirements if r.quote == "place orders online")
    assert orders in cake.linked_requirements
    assert sum(s.origin == "llm" for s in offered.scenarios) <= 1
    assert offered.used_saved_responses


def test_offer_runs_once(offered: ProjectSession) -> None:
    chain, provider = scripted_chain({})
    assert e06.offer(chain, offered) is offered and provider.calls == []


def test_ai_failure_falls_back_to_bank_wording(base: ProjectSession) -> None:
    chain, _ = scripted_chain({"scenarios": ProviderUnavailable("down")})
    s = e06.offer(chain, base)
    bank = {b.key: b for b in e06.load_bank()}
    assert s.scenarios and all(x.origin == "bank" for x in s.scenarios)
    assert all(x.situation == bank[x.bank_key or ""].situation for x in s.scenarios)
    assert any("standard bank" in n for n in s.notices)


def test_extra_scenario_needs_two_responses_and_unknown_cards_are_ignored(
    base: ProjectSession,
) -> None:
    reply = {
        "adapted": [{"bank_key": "not_in_bank", "situation": "Made up."}],
        "extra": {
            "title": "One",
            "situation": "Only one answer.",
            "responses": [{"label": "A", "rule": "Do A."}],
        },
    }
    s = e06.offer(scripted_chain({"scenarios": reply})[0], base)
    assert all(x.origin == "bank" for x in s.scenarios)
    assert all(x.situation != "Made up." for x in s.scenarios)


def test_choosing_stores_rule_and_one_follow_up(offered: ProjectSession) -> None:
    cake = last_cake(offered)
    response = cake.responses[0]
    out = e06.choose(offered, cake.id, response.id)
    chosen = last_cake(out.session)
    assert chosen.chosen_response_id == response.id
    assert chosen.source_type is SourceType.CLIENT_ANSWER
    new = out.session.questions[len(offered.questions) :]
    assert [q.text for q in new] == [response.follow_up]
    assert new[0].state is QuestionState.OPEN
    d = out.session.decisions[-1]
    assert (d.id, d.target_id, d.source_type) == (
        out.decision_id,
        cake.id,
        SourceType.CLIENT_ANSWER,
    )
    assert out.session.lock is not None
    assert any(e.item_id == cake.id for e in out.session.lock.must_implement)
    assert response.rule in render_brief(out.session).markdown
    with pytest.raises(e07.NotAllowed, match="Undo"):
        e06.choose(out.session, cake.id, cake.responses[1].id)


def test_undo_choice_removes_rule_and_follow_up(offered: ProjectSession) -> None:
    cake = last_cake(offered)
    out = e06.choose(offered, cake.id, cake.responses[0].id)
    back = e07.revert(out.session, out.decision_id).session
    assert last_cake(back).chosen_response_id is None
    assert last_cake(back).source_type is SourceType.AI_SUGGESTION
    follow = back.questions[len(offered.questions)]
    assert follow.state is QuestionState.REMOVED  # kept in history, not deleted
    assert back.lock is not None
    assert all(e.item_id != cake.id for e in back.lock.must_implement)
    assert cake.responses[0].rule not in render_brief(back).markdown


def test_unknown_scenario_or_response(offered: ProjectSession) -> None:
    with pytest.raises(e07.UnknownTarget):
        e06.choose(offered, "SCN-999", "r1")
    with pytest.raises(e07.UnknownTarget):
        e06.choose(offered, last_cake(offered).id, "zz")


def test_no_match_and_no_extra_is_said_once(base: ProjectSession) -> None:
    plain = base.model_copy(update={"original_text": "Hello there."})
    chain, provider = scripted_chain({"scenarios": {"adapted": [], "extra": None}})
    s = e06.offer(chain, plain)
    assert s.scenarios == [] and any("No standard scenario" in n for n in s.notices)
    assert e06.offer(chain, s) is s and len(provider.calls) == 1
