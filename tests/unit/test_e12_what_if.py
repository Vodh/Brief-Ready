"""E12 what-if explorer: previews what each answer would change, on a copy. Nothing is stored."""

from backend.decision_engine import e07_decisions as e07
from backend.decision_engine import e12_what_if as e12
from backend.orchestration.state_machine import analyze
from backend.shared.models.session import ProjectSession
from tests.helpers import cand, scripted_chain

REQUEST = "We're a small bakery. Customers should be able to place orders online."


def session() -> ProjectSession:
    chain, _ = scripted_chain(
        {
            "extract": {
                "requirements": [
                    cand(
                        text="Customers can place orders online",
                        quote="place orders online",
                        category="feature",
                        proposed_status="unclear",
                        decision_area="functions_and_content",
                    ),
                ]
            },
            "questions": {
                "questions": [
                    {
                        "text": "How should customers pay for their orders?",
                        "type": "multiple_choice",
                        "options": ["Online", "In person"],
                        "decision_area": "functions_and_content",
                        "decision_key": "payment_model",
                        "linked_requirements": ["REQ-001"],
                    },
                    {
                        "text": "Which payment provider should be used?",
                        "type": "text",
                        "decision_area": "functions_and_content",
                        "decision_key": "gateway_selection",
                    },
                ]
            },
        }
    )
    return analyze(REQUEST, chain, "s1", 5000)


def pay(s: ProjectSession) -> str:
    return next(q.id for q in s.questions if q.decision_key == "payment_model")


def test_every_option_is_previewed_and_nothing_is_stored() -> None:
    s = session()
    before = s.model_dump_json()
    w = e12.question_what_if(s, pay(s))
    assert [o.label for o in w.outcomes] == ["Online", "In person"]
    assert s.model_dump_json() == before  # a preview never changes the session


def test_pay_in_person_shows_the_payment_provider_question_is_no_longer_needed() -> None:
    s = session()
    in_person = next(o for o in e12.question_what_if(s, pay(s)).outcomes if o.label == "In person")
    assert [h.text for h in in_person.hides] == ["Which payment provider should be used?"]
    assert any("no longer needed" in line for line in in_person.summary)
    assert [c.id for c in in_person.settles] == ["REQ-001"]
    assert in_person.open_after < in_person.open_before
    assert in_person.note  # the knowledge files' trade-off line for this option
    online = next(o for o in e12.question_what_if(s, pay(s)).outcomes if o.label == "Online")
    assert not online.hides


def test_changing_a_recorded_answer_previews_its_impact_flags() -> None:
    s = session()
    s = e07.answer(s, pay(s), "Online").session
    gateway = next(q.id for q in s.questions if q.decision_key == "gateway_selection")
    s = e07.answer(s, gateway, "Stripe").session
    outcomes = {o.label: o for o in e12.question_what_if(s, pay(s)).outcomes}
    assert outcomes["Online"].current
    assert outcomes["In person"].hides  # the provider question would be hidden, not deleted


def test_a_vague_typed_answer_previews_the_easier_follow_up() -> None:
    s = session()
    gateway = next(q.id for q in s.questions if q.decision_key == "gateway_selection")
    out = e12.one_answer(s, gateway, "not sure", custom=True)
    assert out.easier_follow_up
    assert out.summary[0].startswith("Not specific enough yet")


def test_an_answer_that_cannot_be_recorded_explains_why() -> None:
    s = session()
    out = e12.one_answer(s, pay(s), "Bitcoin")  # not an option and not marked custom
    assert out.error


def test_preview_lines_drop_the_brief_source_tag() -> None:
    assert e12._plain_line("Payment: Online (client answer to Q-014)") == "Payment: Online"
    assert e12._plain_line("Payment: Online") == "Payment: Online"
