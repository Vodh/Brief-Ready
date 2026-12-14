"""E12: what-if explorer (impact preview) · deterministic, no LLM.

"What happens if the client answers X?" For each possible answer to a question (or each response
to a scenario card), E12 applies it to a *copy* of the session with the same engines a real answer
uses (E07 -> E08 -> E04 -> E09), compares the result with the current session, and reports the
difference in plain words: which items get settled, which questions stop being needed, which new
or easier questions appear, which earlier answers get flagged, which conflicts open, and what
enters the build checklist and the Semantic Lock.

Nothing is stored: the copy is thrown away. A preview is not a decision (rule 4); only a person
choosing an answer records one. The one-line trade-off notes shown with each answer are
suggestions too (from the AI or the knowledge files).
"""

import re
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from backend.decision_engine import e06_scenarios as e06
from backend.decision_engine import e07_decisions as e07
from backend.orchestration.e10_brief_generator import brief_data
from backend.shared.models.enums import QuestionState, QuestionType, Status
from backend.shared.models.question import Question
from backend.shared.models.session import ProjectSession

QS = QuestionState
MAX_LISTED = 4  # name at most this many items in one summary line


class Change(BaseModel):
    id: str
    text: str
    detail: str | None = None


class WhatIfOutcome(BaseModel):
    """What one possible answer would change. Computed on a copy; nothing is recorded."""

    label: str  # the answer as shown ("In person", "Yes", "2027-06-01")
    value: str | int | float | bool | None = None
    custom: bool = False
    current: bool = False  # this is the answer already recorded
    note: str | None = None  # one-line trade-off for this answer (suggestion)
    suggested: bool = False  # this is the question's suggested answer
    error: str | None = None  # why this answer could not be previewed
    summary: list[str] = Field(default_factory=list)  # plain-language lines, most important first
    settles: list[Change] = Field(default_factory=list)  # items that become confirmed
    reopens: list[Change] = Field(default_factory=list)  # confirmed items that become open again
    hides: list[Change] = Field(default_factory=list)  # questions no longer needed (with reason)
    shows: list[Change] = Field(default_factory=list)  # hidden questions that come back
    asks: list[Change] = Field(default_factory=list)  # new questions it raises
    easier_follow_up: bool = False  # the answer is too vague: an easier question would follow
    flags: list[Change] = Field(default_factory=list)  # items flagged for review
    conflicts: list[str] = Field(default_factory=list)  # new conflicts (descriptions)
    clears_conflicts: list[str] = Field(default_factory=list)
    builds: list[str] = Field(default_factory=list)  # enters the deliverables checklist
    excludes: list[str] = Field(default_factory=list)  # goes under "Not included"
    must_implement: list[Change] = Field(default_factory=list)  # enters the Semantic Lock
    open_before: int = 0  # open questions now
    open_after: int = 0  # open questions after this answer


class WhatIf(BaseModel):
    target_id: str  # a question (Q-...) or a scenario (SCN-...)
    title: str
    outcomes: list[WhatIfOutcome]


def _open(session: ProjectSession) -> int:
    return sum(1 for q in session.questions if q.state in (QS.OPEN, QS.DEFERRED))


def _names(items: list[Change]) -> str:
    shown = [f"“{c.text}”" for c in items[:MAX_LISTED]]
    more = len(items) - len(shown)
    return ", ".join(shown) + (f" and {more} more" if more > 0 else "")


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def diff(before: ProjectSession, after: ProjectSession, out: WhatIfOutcome) -> WhatIfOutcome:
    """Fill `out` with what changed between two sessions (before is the live one)."""
    qb = {q.id: q for q in before.questions}
    for q in after.questions:
        old = qb.get(q.id)
        if old is None:
            if q.state in (QS.OPEN, QS.DEFERRED):
                out.asks.append(
                    Change(id=q.id, text=q.text, detail="easier" if q.follow_up_round else None)
                )
                out.easier_follow_up = out.easier_follow_up or q.follow_up_round > 0
            continue
        if q.state is QS.HIDDEN and old.state is not QS.HIDDEN:
            out.hides.append(Change(id=q.id, text=q.text, detail=q.hidden_reason))
        elif old.state is QS.HIDDEN and q.state is not QS.HIDDEN:
            out.shows.append(Change(id=q.id, text=q.text))

    rb = {r.id: r for r in before.requirements}
    for r in after.requirements:
        was = rb.get(r.id)
        if was is None:
            continue
        if r.status is Status.CONFIRMED and was.status is not Status.CONFIRMED:
            out.settles.append(Change(id=r.id, text=r.text))
        elif was.status is Status.CONFIRMED and r.status is not Status.CONFIRMED:
            out.reopens.append(Change(id=r.id, text=was.text))
        for flag in r.flags:
            if flag not in was.flags and flag in ("impact_review", "conflict"):
                out.flags.append(Change(id=r.id, text=r.text, detail=flag))

    open_before = {c.id for c in before.conflicts if not c.resolved}
    open_after = {c.id for c in after.conflicts if not c.resolved}
    out.conflicts = [c.description for c in after.conflicts if c.id in open_after - open_before]
    out.clears_conflicts = [
        c.description for c in before.conflicts if c.id in open_before - open_after
    ]

    locked = {e.item_id for e in before.lock.must_implement} if before.lock else set()
    out.must_implement = [
        Change(id=e.item_id, text=e.text)
        for e in (after.lock.must_implement if after.lock else [])
        if e.item_id not in locked
    ]
    bb, ba = brief_data(before), brief_data(after)
    out.builds = [_plain_line(c) for c in ba["checklist"] if c not in bb["checklist"]]
    out.excludes = [_plain_line(c) for c in ba["not_included"] if c not in bb["not_included"]]
    out.open_before, out.open_after = _open(before), _open(after)
    out.summary = _summary(out)
    return out


_SOURCE_TAG = re.compile(r"\s*\(client answer to Q-\d+(?:: [^)]*)?\)$")


def _plain_line(line: str) -> str:
    """Checklist lines carry "(client answer to Q-014)" for the brief; a preview does not."""
    return _SOURCE_TAG.sub("", line)


def _summary(o: WhatIfOutcome) -> list[str]:
    lines: list[str] = []
    if o.easier_follow_up:
        lines.append("Not specific enough yet: an easier follow-up question would come next.")
    if o.conflicts:
        lines.append(f"Opens {_plural(len(o.conflicts), 'conflict')} to settle with the client.")
    if o.flags:
        lines.append(
            f"Flags {_plural(len(o.flags), 'item')} for review, because "
            f"{'it rests' if len(o.flags) == 1 else 'they rest'} on this decision."
        )
    if o.settles:
        lines.append(f"Settles {_plural(len(o.settles), 'item')}: {_names(o.settles)}.")
    if o.reopens:
        lines.append(f"Re-opens {_plural(len(o.reopens), 'item')}: {_names(o.reopens)}.")
    if o.builds:
        lines.append(f"Adds to the build checklist: {'; '.join(o.builds[:MAX_LISTED])}.")
    if o.excludes:
        lines.append(f"Leaves out: {'; '.join(o.excludes[:MAX_LISTED])}.")
    if o.hides:
        lines.append(f"{_plural(len(o.hides), 'question')} no longer needed: {_names(o.hides)}.")
    if o.shows:
        lines.append(f"Brings back {_plural(len(o.shows), 'question')}: {_names(o.shows)}.")
    new = [c for c in o.asks if c.detail != "easier"]
    if new:
        lines.append(f"Raises {_plural(len(new), 'new question')}: {_names(new)}.")
    if o.clears_conflicts:
        lines.append(f"Settles {_plural(len(o.clears_conflicts), 'conflict')}.")
    if o.open_after != o.open_before:
        lines.append(f"Open questions: {o.open_before} → {o.open_after}.")
    if not lines:
        lines.append("Records the answer; nothing else in the brief changes.")
    return lines


def _preview(
    session: ProjectSession, label: str, apply: Callable[[ProjectSession], e07.Outcome]
) -> WhatIfOutcome:
    out = WhatIfOutcome(label=label, open_before=_open(session), open_after=_open(session))
    try:
        after = apply(session).session
    except e07.DecisionError as exc:
        out.error = str(exc)
        return out
    return diff(session, after, out)


def _candidates(q: Question) -> list[tuple[str, Any, bool]]:
    """(label, value, custom) for every answer worth previewing."""
    if q.type is QuestionType.MULTIPLE_CHOICE:
        return [(o, o, False) for o in q.options]
    if q.type is QuestionType.YES_NO:
        return [("Yes", True, False), ("No", False, False)]
    if q.suggested_answer is not None:
        return [(q.suggested_answer, q.suggested_answer, False)]
    return []


def _is_current(q: Question, value: Any, custom: bool) -> bool:
    a = q.answer
    return (
        q.state is QS.ANSWERED
        and a is not None
        and not a.not_decided
        and a.value == value
        and a.custom == custom
    )


def question_what_if(session: ProjectSession, qid: str) -> WhatIf:
    """Preview every offered answer to one question."""
    q = e07.find_q(session, qid)
    if q.state in (QS.HIDDEN, QS.REMOVED):
        raise e07.NotAllowed(f"{qid} is not active, so there is nothing to preview.")
    outcomes = [
        one_answer(session, qid, value, custom=custom) for _, value, custom in _candidates(q)
    ]
    return WhatIf(target_id=qid, title=q.text, outcomes=outcomes)


def one_answer(
    session: ProjectSession, qid: str, value: Any, *, custom: bool = False
) -> WhatIfOutcome:
    """Preview one answer (an offered one or a typed one) to one question."""
    q = e07.find_q(session, qid)
    label = e07.tidy(str(value)) if not isinstance(value, bool) else ("Yes" if value else "No")
    if _is_current(q, value, custom):
        out = WhatIfOutcome(
            label=label,
            value=value,
            custom=custom,
            current=True,
            open_before=_open(session),
            open_after=_open(session),
            summary=["This is the answer already recorded."],
        )
    else:
        out = _preview(session, label, lambda s: e07.answer(s, qid, value, custom=custom))
        out.value, out.custom = value, custom
    out.note = q.option_notes.get(label) if not custom else None
    out.suggested = not custom and q.suggested_answer == label
    return out


def _chooser(scenario_id: str, response_id: str) -> Callable[[ProjectSession], e07.Outcome]:
    return lambda s: e06.choose(s, scenario_id, response_id)


def scenario_what_if(session: ProjectSession, scenario_id: str) -> WhatIf:
    """Preview every response to one scenario card."""
    s = next((x for x in session.scenarios if x.id == scenario_id), None)
    if s is None:
        raise e07.UnknownTarget(f"No scenario {scenario_id} in this session.")
    outcomes = []
    for r in s.responses:
        if s.chosen_response_id == r.id:
            out = WhatIfOutcome(
                label=r.label,
                value=r.id,
                current=True,
                note=r.rule,
                open_before=_open(session),
                open_after=_open(session),
                summary=["This is the response already chosen."],
            )
        else:
            out = _preview(session, r.label, _chooser(scenario_id, r.id))
            out.value, out.note = r.id, r.rule
        outcomes.append(out)
    return WhatIf(target_id=scenario_id, title=s.title, outcomes=outcomes)
