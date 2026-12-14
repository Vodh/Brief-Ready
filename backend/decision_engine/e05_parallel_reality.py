"""E05: Parallel Reality simulator (Improvement 1).

For one item whose wording can be read several ways, one LLM call proposes 2 (max 3) readings, each
with a short description, consequences and one follow-up question. They stay `ai_suggestion` until
a person chooses one. Choosing (recorded as a reversible Decision):
- rewrites the item as "<original>. Chosen reading: <label>: <description>", keeping its quote as
  evidence, and approves it (an approved user_edit with a validated quote, rule 4);
- adds the reading's follow-up question to the queue, linked to the item;
- re-ranks the queue and refreshes the lock (E07 refresh).

Only items with a validated quote can be interpreted: there must be client words to read.
"""

import json

from pydantic import BaseModel, ConfigDict, Field

from backend.decision_engine import e07_decisions as e07
from backend.requirement_engine.e02_evidence import next_id
from backend.shared.llm.base import LLMChain, LLMResult, load_prompt, render, wrap_untrusted
from backend.shared.models.enums import (
    DecisionAction,
    Flag,
    QuestionType,
    ReviewState,
    SourceType,
    Status,
)
from backend.shared.models.interpretation import Interpretation, InterpretationOption
from backend.shared.models.question import Question
from backend.shared.models.requirement import RequirementRecord
from backend.shared.models.session import ProjectSession

PROMPT = ("interpretations", "v2")
MAX_READINGS = 3
OPTION_IDS = ("A", "B", "C")


class ReadingsUnavailable(RuntimeError):
    """The LLM step gave fewer than two usable readings. Nothing is invented in their place."""


class ReadingCandidate(BaseModel):
    model_config = ConfigDict(
        extra="ignore",
        json_schema_extra={"required": ["label", "description", "consequences", "follow_up"]},
    )

    label: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=400)
    consequences: list[str] = Field(default_factory=list)
    follow_up: str | None = None


class ReadingsOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    readings: list[ReadingCandidate]


def can_interpret(r: RequirementRecord) -> str | None:
    """None if the item can be interpreted, else the reason it cannot."""
    if r.review_state is ReviewState.REJECTED:
        return f"{r.id} was rejected."
    if r.quote is None:
        return f"{r.id} has no quote from the request, so there are no client words to read."
    if r.status is Status.CONFIRMED and r.review_state is ReviewState.APPROVED:
        return f"{r.id} is already confirmed and approved."
    return None


def build_prompt(original: str, r: RequirementRecord) -> str:
    return render(
        load_prompt(*PROMPT).text,
        # Item fields come from the untrusted request, so they go inside the data delimiters too.
        item=wrap_untrusted(
            json.dumps(
                {
                    "id": r.id,
                    "text": r.text,
                    "quote": r.quote or "",
                    "unclear": r.open_detail or "not stated",
                },
                ensure_ascii=False,
                indent=2,
            )
        ),
        request=wrap_untrusted(original),
    )


def request_readings(
    chain: LLMChain, original: str, r: RequirementRecord
) -> LLMResult[ReadingsOutput]:
    return chain.run(
        task="interpretations",
        system=load_prompt("system").text,
        prompt=build_prompt(original, r),
        untrusted_input=original,
        schema=ReadingsOutput,
        temperature=0.2,
        fixture_key=r.id,
    )


def build_options(candidates: list[ReadingCandidate]) -> list[InterpretationOption]:
    """Keep up to three clearly different readings (distinct labels), with clean text."""
    out: list[InterpretationOption] = []
    seen: set[str] = set()
    for c in candidates:
        label = c.label.strip()
        if not label or label.lower() in seen or not c.description.strip():
            continue
        seen.add(label.lower())
        follow = (c.follow_up or "").strip() or None
        out.append(
            InterpretationOption(
                id=OPTION_IDS[len(out)],
                label=label,
                description=c.description.strip(),
                consequences=[x.strip() for x in c.consequences if x.strip()][:3],
                follow_up=follow,
            )
        )
        if len(out) == MAX_READINGS:
            break
    return out


def interpret(chain: LLMChain, session: ProjectSession, req_id: str) -> ProjectSession:
    """Add readings for one item (one LLM call). An existing set is returned unchanged."""
    r = e07.find_req(session, req_id)
    if any(i.requirement_id == req_id for i in session.interpretations):
        return session
    why_not = can_interpret(r)
    if why_not:
        raise e07.NotAllowed(why_not)
    result = request_readings(chain, session.original_text, r)
    options = build_options(result.data.readings) if result.data else []
    if len(options) < 2:
        raise ReadingsUnavailable(result.error or "the AI step did not give two different readings")
    interpretation = Interpretation(requirement_id=req_id, options=options)
    update: dict[str, object] = {
        "interpretations": [*session.interpretations, interpretation],
        "prompt_versions": {**session.prompt_versions, "interpretations": "_".join(PROMPT)},
    }
    if result.from_fixture:
        update["used_saved_responses"] = True
    return session.model_copy(update=update)


def choose(session: ProjectSession, req_id: str, option_id: str) -> e07.Outcome:
    """Record the person's choice of reading (after asking the client). Reversible."""
    r = e07.find_req(session, req_id)
    interp = next((i for i in session.interpretations if i.requirement_id == req_id), None)
    if interp is None:
        raise e07.UnknownTarget(f"No readings for {req_id} yet.")
    option = next((o for o in interp.options if o.id == option_id), None)
    if option is None:
        raise e07.UnknownTarget(f"No reading {option_id} for {req_id}.")
    if interp.chosen_option_id is not None:
        raise e07.NotAllowed(f"A reading is already chosen for {req_id}. Undo that choice first.")
    why_not = can_interpret(r)
    if why_not:
        raise e07.NotAllowed(why_not)
    conflicts = e07.open_conflicts_of(session, req_id)
    if conflicts:
        raise e07.NotAllowed(
            f"{req_id} is in an unresolved conflict ({conflicts[0].id}). Settle it first."
        )

    text = f"{r.text.strip().rstrip('.')}. Chosen reading: {option.label}: {option.description}"
    new = e07.rebuild(
        r,
        text=text,
        status=Status.CONFIRMED,
        source_type=SourceType.USER_EDIT,
        review_state=ReviewState.APPROVED,
        open_detail=None,
        flags=[f for f in r.flags if f not in (Flag.VAGUE, Flag.IMPACT_REVIEW)],
    )
    new = e07.log_event(
        new,
        e07.make_event(
            "reading_chosen",
            SourceType.USER_EDIT,
            field="text",
            before=r.text,
            after=text,
            note=f"Reading {option.id}: {option.label}",
        ),
    )
    reqs = [new if x.id == req_id else x for x in session.requirements]
    interps = [
        (
            i.model_copy(
                update={"chosen_option_id": option.id, "source_type": SourceType.USER_EDIT}
            )
            if i.requirement_id == req_id
            else i
        )
        for i in session.interpretations
    ]
    follow_ups: list[Question] = []
    if option.follow_up:
        follow_ups.append(
            Question(
                id=next_id("Q", [q.id for q in session.questions]),
                text=option.follow_up,
                type=QuestionType.TEXT,
                linked_requirements=[req_id],
                decision_area=r.decision_area,
                source_type=SourceType.AI_SUGGESTION,
                history=[
                    e07.make_event(
                        "follow_up",
                        SourceType.AI_SUGGESTION,
                        note=f'Asked because reading "{option.label}" was chosen for {req_id}.',
                    )
                ],
            )
        )
    session = session.model_copy(
        update={
            "requirements": reqs,
            "interpretations": interps,
            "questions": [*session.questions, *follow_ups],
        }
    )
    after = json.loads(e07.snap(new, e07.REQ_FIELDS))
    after.update(reading=option.id, follow_ups=[q.id for q in follow_ups])
    session, did = e07.record_decision(
        session,
        DecisionAction.EDIT,
        req_id,
        SourceType.USER_EDIT,
        before=e07.snap(r, e07.REQ_FIELDS),
        after=json.dumps(after, sort_keys=True),
        note=f"Chose reading {option.id}: {option.label}",
    )
    return e07.Outcome(e07.refresh(session, did), did)
