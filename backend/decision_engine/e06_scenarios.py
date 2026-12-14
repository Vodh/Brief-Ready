"""E06: scenario-based clarification (Improvement 2).

The curated bank (knowledge/scenario_bank.yaml) comes first: a scenario is offered when its trigger
words appear in the request. One LLM call may only (a) reword each offered card's situation to fit
the client and (b) propose ONE extra scenario. The bank's responses and rules are never rewritten.

Choosing a response (a reversible Decision) stores it as a business rule the client chose. That
rule is Must implement in the Semantic Lock and appears in the brief, and its one follow-up
question joins the queue.
"""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from backend.decision_engine import e07_decisions as e07
from backend.requirement_engine.e01_extraction import FALLBACK_AREA, load_areas, normalise_area
from backend.requirement_engine.e02_evidence import next_id
from backend.shared.llm.base import LLMChain, LLMResult, load_prompt, render, wrap_untrusted
from backend.shared.models.enums import DecisionAction, QuestionType, ReviewState, SourceType
from backend.shared.models.question import Question
from backend.shared.models.scenario import Scenario, ScenarioResponse
from backend.shared.models.session import ProjectSession
from backend.shared.paths import KNOWLEDGE_DIR

BANK_PATH = KNOWLEDGE_DIR / "scenario_bank.yaml"
PROMPT = ("scenarios", "v1")
MAX_BANK = 3
MAX_SITUATION = 400
SCN_FIELDS = ("chosen_response_id", "source_type")


@dataclass(frozen=True)
class BankScenario:
    key: str
    title: str
    decision_area: str
    triggers: tuple[str, ...]
    situation: str
    responses: tuple[ScenarioResponse, ...]


@lru_cache(maxsize=1)
def load_bank(path: Path = BANK_PATH) -> tuple[BankScenario, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return tuple(
        BankScenario(
            key=key,
            title=body["title"],
            decision_area=body["decision_area"],
            triggers=tuple(str(t).lower() for t in body.get("triggers", [])),
            situation=body["situation"],
            responses=tuple(ScenarioResponse.model_validate(r) for r in body["responses"]),
        )
        for key, body in raw.items()
    )


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9']+", text.lower()))


def match_bank(text: str, limit: int = MAX_BANK) -> list[BankScenario]:
    """Bank scenarios whose trigger words appear in the request, most triggers first."""
    words = _words(text)
    scored = [(len(set(b.triggers) & words), i, b) for i, b in enumerate(load_bank())]
    return [b for n, _, b in sorted(scored, key=lambda x: (-x[0], x[1])) if n > 0][:limit]


class AdaptedSituation(BaseModel):
    model_config = ConfigDict(extra="ignore")
    bank_key: str
    situation: str


class ExtraResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    label: str = Field(min_length=1, max_length=80)
    rule: str = Field(min_length=1, max_length=300)
    follow_up: str | None = None


class ExtraScenario(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str = Field(min_length=1, max_length=100)
    situation: str = Field(min_length=1, max_length=MAX_SITUATION)
    decision_area: str | None = None
    responses: list[ExtraResponse]


class ScenariosOutput(BaseModel):
    model_config = ConfigDict(extra="ignore", json_schema_extra={"required": ["adapted", "extra"]})
    adapted: list[AdaptedSituation] = Field(default_factory=list)
    extra: ExtraScenario | None = None


def build_prompt(original: str, cards: list[BankScenario]) -> str:
    listing = json.dumps(
        [{"bank_key": b.key, "title": b.title, "situation": b.situation} for b in cards],
        indent=2,
    )
    return render(
        load_prompt(*PROMPT).text,
        cards=listing,
        decision_areas=", ".join(a.key for a in load_areas()),
        request=wrap_untrusted(original),
    )


def request_scenarios(
    chain: LLMChain, original: str, cards: list[BankScenario]
) -> LLMResult[ScenariosOutput]:
    return chain.run(
        task="scenarios",
        system=load_prompt("system").text,
        prompt=build_prompt(original, cards),
        untrusted_input=original,
        schema=ScenariosOutput,
        temperature=0.2,
    )


def _links(session: ProjectSession, triggers: tuple[str, ...]) -> list[str]:
    wanted = set(triggers)
    return [
        r.id
        for r in session.requirements
        if r.quote and r.review_state is not ReviewState.REJECTED and wanted & _words(r.quote)
    ]


def build_scenarios(
    session: ProjectSession, cards: list[BankScenario], output: ScenariosOutput | None
) -> list[Scenario]:
    adapted = {}
    if output is not None:
        for a in output.adapted:
            text = a.situation.strip()
            if text and len(text) <= MAX_SITUATION:
                adapted[a.bank_key] = text
    ids: list[str] = [s.id for s in session.scenarios]
    out: list[Scenario] = []
    for b in cards:
        sid = next_id("SCN", ids)
        ids.append(sid)
        out.append(
            Scenario(
                id=sid,
                origin="bank",
                bank_key=b.key,
                title=b.title,
                situation=adapted.get(b.key, b.situation),
                responses=list(b.responses),
                linked_requirements=_links(session, b.triggers),
                decision_area=b.decision_area,
            )
        )
    extra = output.extra if output is not None else None
    if extra is not None:
        responses = [
            ScenarioResponse(
                id=f"r{i + 1}",
                label=r.label.strip(),
                rule=r.rule.strip(),
                follow_up=(r.follow_up or "").strip() or None,
            )
            for i, r in enumerate(extra.responses[:4])
            if r.label.strip() and r.rule.strip()
        ]
        if len(responses) >= 2:
            sid = next_id("SCN", ids)
            out.append(
                Scenario(
                    id=sid,
                    origin="llm",
                    title=extra.title.strip(),
                    situation=extra.situation.strip(),
                    responses=responses,
                    decision_area=normalise_area(extra.decision_area or "") or FALLBACK_AREA,
                )
            )
    return out


def offered(session: ProjectSession) -> bool:
    """Scenarios were already offered (even if none fit), so no new AI call is needed."""
    return bool(session.scenarios) or "scenarios" in session.prompt_versions


def offer(chain: LLMChain, session: ProjectSession) -> ProjectSession:
    """Add scenario cards (at most one LLM call per session). Existing cards are kept."""
    if offered(session):
        return session
    cards = match_bank(session.original_text)
    result = request_scenarios(chain, session.original_text, cards)
    scenarios = build_scenarios(session, cards, result.data)
    notices = list(session.notices)
    if not scenarios:
        notices.append("No standard scenario matches this request, and the AI proposed none.")
    elif result.data is None:
        notices.append("Scenario wording is from the standard bank (the AI step was unavailable).")
    update: dict[str, object] = {
        "scenarios": scenarios,
        "notices": notices,
        "prompt_versions": {**session.prompt_versions, "scenarios": "_".join(PROMPT)},
    }
    if result.from_fixture:
        update["used_saved_responses"] = True
    return session.model_copy(update=update)


def choose(session: ProjectSession, scenario_id: str, response_id: str) -> e07.Outcome:
    """Record the client's chosen response: a business rule plus its one follow-up. Reversible."""
    scenario = next((s for s in session.scenarios if s.id == scenario_id), None)
    if scenario is None:
        raise e07.UnknownTarget(f"No scenario {scenario_id} in this session.")
    response = next((r for r in scenario.responses if r.id == response_id), None)
    if response is None:
        raise e07.UnknownTarget(f"No response {response_id} in {scenario_id}.")
    if scenario.chosen_response_id is not None:
        raise e07.NotAllowed(f"{scenario_id} already has a chosen rule. Undo that choice first.")

    chosen = e07.rebuild(
        scenario, chosen_response_id=response.id, source_type=SourceType.CLIENT_ANSWER
    )
    follow_ups: list[Question] = []
    if response.follow_up:
        follow_ups.append(
            Question(
                id=next_id("Q", [q.id for q in session.questions]),
                text=response.follow_up,
                type=QuestionType.TEXT,
                decision_area=scenario.decision_area or FALLBACK_AREA,
                source_type=SourceType.AI_SUGGESTION,
                history=[
                    e07.make_event(
                        "follow_up",
                        SourceType.AI_SUGGESTION,
                        note=f'Asked because "{response.label}" was chosen in {scenario_id}.',
                    )
                ],
            )
        )
    session = session.model_copy(
        update={
            "scenarios": [chosen if s.id == scenario_id else s for s in session.scenarios],
            "questions": [*session.questions, *follow_ups],
        }
    )
    after = json.loads(e07.snap(chosen, SCN_FIELDS))
    after["follow_ups"] = [q.id for q in follow_ups]
    session, did = e07.record_decision(
        session,
        DecisionAction.ANSWER,
        scenario_id,
        SourceType.CLIENT_ANSWER,
        before=e07.snap(scenario, SCN_FIELDS),
        after=json.dumps(after, sort_keys=True),
        note=f"Chose: {response.label}",
    )
    return e07.Outcome(e07.refresh(session, did), did)
