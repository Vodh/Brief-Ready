"""E07: decision & approval engine. Python state only, no LLM.

Requirement actions: approve, reject, edit, defer.
Question actions: answer (or "Not decided yet"), defer, add, edit, remove.

Every action:
1. records a Decision (who, what, when, source_type) with a JSON snapshot of the item before
   and after, and adds a ChangeEvent to the item's own history;
2. calls `refresh`, which re-derives everything that depends on the answers:
   - hides questions that a recorded answer made irrelevant, with a reason (E08). If that answer
     changes, they come back. Nothing is deleted;
   - applies client answers to linked items. An item is Confirmed by answer only when every one
     of its live linked questions has a real client answer (rule 1 as amended, docs/decisions.md);
   - settles or reopens conflicts;
   - re-ranks the questions (E04) and rebuilds the Semantic Lock (E09);
   - re-validates the whole session (E02 invariants in ProjectSession). A change that would break
     the evidence contract is refused and never stored.

When an answer changes, items that depend on it are flagged `impact_review`, which blocks the lock
until a person approves them again (E08 impact flags). Any decision can be reverted, and
history is kept.
"""

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.clarification_engine import e03_question_form as e03
from backend.clarification_engine.e03_question_form import value_label
from backend.decision_engine import e08_dependencies as e08
from backend.decision_engine import e09_semantic_lock as e09
from backend.requirement_engine import e04_ranking as e04
from backend.requirement_engine.e01_extraction import (
    FALLBACK_AREA,
    FLAG_UNVERIFIED,
    find_vague_terms,
    load_areas,
    normalise_area,
)
from backend.requirement_engine.e02_evidence import locate_quote, next_id
from backend.shared.models.decision import Conflict, Decision
from backend.shared.models.enums import (
    Actor,
    Category,
    DecisionAction,
    Flag,
    QuestionState,
    QuestionType,
    ReviewState,
    SourceType,
    Status,
)
from backend.shared.models.question import (
    MAX_FOLLOW_UP_ROUND,
    Answer,
    Question,
    normalise_suggestion,
    note_keys,
)
from backend.shared.models.requirement import ChangeEvent, RequirementRecord
from backend.shared.models.session import ProjectSession

A = DecisionAction
QS = QuestionState
REQ_FIELDS = (
    "text",
    "category",
    "status",
    "source_type",
    "quote",
    "span",
    "decision_area",
    "open_detail",
    "review_state",
    "flags",
)
Q_FIELDS = (
    "text",
    "type",
    "options",
    "linked_requirements",
    "decision_area",
    "decision_key",
    "explanation",
    "suggested_answer",
    "state",
    "hidden_reason",
    "answer",
    "impact",
    "risk",
    "effort",
)
PRE_ANSWER_FIELDS = ("text", "status", "source_type", "open_detail", "review_state", "flags")
EV_CONFIRMED_BY_ANSWER = "confirmed_by_answer"
MAX_TEXT = 2000
AnswerValue = str | int | float | bool | None
M = TypeVar("M", bound=BaseModel)
Item = TypeVar("Item", RequirementRecord, Question)


# --- errors (the API maps them to 404 / 409 / 422) ------------------------------


class DecisionError(ValueError):
    """Base class: the action was refused and nothing was stored."""


class UnknownTarget(DecisionError):
    """No such requirement, question or decision in this session."""


class NotAllowed(DecisionError):
    """The action does not fit the item's current state."""


class InvalidChange(DecisionError):
    """The input is malformed or would break the evidence contract."""


# --- inputs ----------------------------------------------------------------------


class RequirementChanges(BaseModel):
    """Fields a person may edit. Status is never set directly: it follows from the evidence."""

    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=MAX_TEXT)
    quote: str | None = Field(default=None, max_length=MAX_TEXT)  # "" or null removes it
    category: Category | None = None
    decision_area: str | None = None
    open_detail: str | None = Field(default=None, max_length=MAX_TEXT)


class QuestionDraft(BaseModel):
    """A question added by a person."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_TEXT)
    type: QuestionType = QuestionType.TEXT
    options: list[str] = Field(default_factory=list, max_length=10)
    linked_requirements: list[str] = Field(default_factory=list)
    decision_area: str | None = None
    decision_key: str | None = None
    impact: int = 3
    risk: int = 3
    effort: int = 3


class QuestionChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, min_length=1, max_length=MAX_TEXT)
    type: QuestionType | None = None
    options: list[str] | None = Field(default=None, max_length=10)
    linked_requirements: list[str] | None = None
    decision_area: str | None = None
    impact: int | None = None
    risk: int | None = None
    effort: int | None = None


@dataclass(frozen=True)
class Outcome:
    session: ProjectSession
    decision_id: str


# --- small helpers ---------------------------------------------------------------


def tidy(text: str) -> str:
    """Presentation only: one space between words, no trailing full stop, a capital first
    letter. The words themselves are never changed: a client answer is evidence."""
    out = " ".join(text.split()).rstrip(" .")
    return out[:1].upper() + out[1:] if out else out


def answer_label(answer: Answer | None) -> str:
    if answer is None:
        return ""
    if answer.not_decided:
        return "Not decided yet"
    if isinstance(answer.value, bool):
        return "Yes" if answer.value else "No"
    return tidy(str(answer.value))


def snap(model: BaseModel, fields: Sequence[str]) -> str:
    return json.dumps(model.model_dump(mode="json", include=set(fields)), sort_keys=True)


def rebuild(model: M, **update: Any) -> M:
    """Copy with changes *and* full validation (model_copy alone does not validate)."""
    try:
        return type(model).model_validate({**model.model_dump(), **update})
    except ValidationError as exc:
        raise InvalidChange(_first_error(exc)) from exc


def _first_error(exc: ValidationError) -> str:
    err = exc.errors()[0]
    return str(err.get("msg", "invalid change")).removeprefix("Value error, ")


def make_event(
    action: str,
    source: SourceType,
    *,
    field: str | None = None,
    before: object = None,
    after: object = None,
    note: str | None = None,
    actor: Actor = Actor.USER,
) -> ChangeEvent:
    return ChangeEvent(
        actor=actor,
        action=action,
        source_type=source,
        field=field,
        before=None if before is None else str(before),
        after=None if after is None else str(after),
        note=note,
    )


def log_event(item: Item, event: ChangeEvent) -> Item:
    return item.model_copy(update={"history": [*item.history, event]})


def find_req(session: ProjectSession, rid: str) -> RequirementRecord:
    for r in session.requirements:
        if r.id == rid:
            return r
    raise UnknownTarget(f"No requirement {rid} in this session.")


def find_q(session: ProjectSession, qid: str) -> Question:
    for q in session.questions:
        if q.id == qid:
            return q
    raise UnknownTarget(f"No question {qid} in this session.")


def _swap_req(session: ProjectSession, new: RequirementRecord) -> ProjectSession:
    reqs = [new if r.id == new.id else r for r in session.requirements]
    return session.model_copy(update={"requirements": reqs})


def _swap_q(session: ProjectSession, new: Question) -> ProjectSession:
    qs = [new if q.id == new.id else q for q in session.questions]
    return session.model_copy(update={"questions": qs})


def record_decision(
    session: ProjectSession,
    action: DecisionAction,
    target_id: str,
    source: SourceType,
    *,
    before: str | None,
    after: str | None,
    note: str | None = None,
    reverts: str | None = None,
) -> tuple[ProjectSession, str]:
    did = next_id("DEC", [d.id for d in session.decisions])
    decision = Decision(
        id=did,
        action=action,
        target_id=target_id,
        actor=Actor.USER,
        source_type=source,
        before=before,
        after=after,
        note=note,
        reverts=reverts,
    )
    return session.model_copy(update={"decisions": [*session.decisions, decision]}), did


def open_conflicts_of(session: ProjectSession, item_id: str) -> list[Conflict]:
    return [c for c in session.conflicts if not c.resolved and item_id in c.item_ids]


def _real_answer(q: Question) -> bool:
    return (
        q.state is QS.ANSWERED
        and q.answer is not None
        and not q.answer.not_decided
        and q.answer.source_type is SourceType.CLIENT_ANSWER
    )


# --- requirement actions --------------------------------------------------------


def decide(
    session: ProjectSession,
    target_id: str,
    action: DecisionAction,
    *,
    changes: RequirementChanges | None = None,
    note: str | None = None,
) -> Outcome:
    r = find_req(session, target_id)
    if action is A.APPROVE:
        new = _approve(session, r)
    elif action is A.REJECT:
        if r.review_state is ReviewState.REJECTED:
            raise NotAllowed(f"{r.id} is already rejected.")
        new = rebuild(r, review_state=ReviewState.REJECTED)
    elif action is A.DEFER:
        if r.review_state is ReviewState.DEFERRED:
            raise NotAllowed(f"{r.id} is already deferred.")
        new = rebuild(r, review_state=ReviewState.DEFERRED)
    elif action is A.EDIT:
        new = _edit(session, r, changes or RequirementChanges())
    else:
        raise InvalidChange("Answers are recorded on questions, not on requirements.")

    new = log_event(
        new,
        make_event(
            action.value,
            SourceType.USER_EDIT,
            field="review_state",
            before=r.review_state.value,
            after=new.review_state.value,
            note=note,
        ),
    )
    session = _swap_req(session, new)
    session, did = record_decision(
        session,
        action,
        r.id,
        SourceType.USER_EDIT,
        before=snap(r, REQ_FIELDS),
        after=snap(new, REQ_FIELDS),
        note=note,
    )
    return Outcome(refresh(session, did), did)


def _approve(session: ProjectSession, r: RequirementRecord) -> RequirementRecord:
    if r.review_state is ReviewState.APPROVED:
        raise NotAllowed(f"{r.id} is already approved.")
    by_answer = r.status is Status.CONFIRMED and r.source_type is SourceType.CLIENT_ANSWER
    if r.quote is None and not by_answer:
        raise NotAllowed(
            f"{r.id} has no evidence yet. Answer its question, or add a quote from the request "
            "by editing it, before approving."
        )
    if r.source_type is SourceType.AI_SUGGESTION:
        raise NotAllowed(f"{r.id} is an AI suggestion. Edit it to confirm its evidence first.")
    conflicts = open_conflicts_of(session, r.id)
    if conflicts:
        raise NotAllowed(
            f"{r.id} is part of an unresolved conflict ({conflicts[0].id}). Answer its question "
            "or reject the other item first."
        )
    update: dict[str, Any] = {
        "review_state": ReviewState.APPROVED,
        "flags": [f for f in r.flags if f != Flag.IMPACT_REVIEW],
    }
    if r.status is Status.UNCLEAR:
        # A person approves the client's wording as it stands.
        update["status"] = Status.CONFIRMED
    return rebuild(r, **update)


def _edit(
    session: ProjectSession, r: RequirementRecord, changes: RequirementChanges
) -> RequirementRecord:
    fields = changes.model_fields_set
    if not fields:
        raise InvalidChange("Nothing to change.")
    upd: dict[str, Any] = {}
    status, source, flags = r.status, r.source_type, list(r.flags)

    if "text" in fields:
        text = (changes.text or "").strip()
        if not text:
            raise InvalidChange("The requirement text cannot be empty.")
        if text != r.text:
            upd["text"] = text
            if source in (SourceType.CLIENT_QUOTE, SourceType.AI_SUGGESTION):
                source = SourceType.USER_EDIT
    if "category" in fields and changes.category is not None:
        upd["category"] = changes.category
    if "decision_area" in fields:
        area = normalise_area(changes.decision_area or "")
        if area is None:
            raise InvalidChange(f"Unknown decision area: {changes.decision_area!r}.")
        upd["decision_area"] = area
        flags = [f for f in flags if f != "area_guessed"]
    if "open_detail" in fields:
        upd["open_detail"] = (changes.open_detail or "").strip() or None

    if "quote" in fields:
        wanted = (changes.quote or "").strip()
        if wanted:
            match = locate_quote(session.original_text, wanted, r.span[0] if r.span else None)
            if match is None:
                raise InvalidChange(
                    "That quote is not in the original request. Copy it exactly from the request."
                )
            upd["quote"], upd["span"] = match.quote, (match.start, match.end)
            flags = [f for f in flags if f not in (FLAG_UNVERIFIED, Flag.VAGUE)]
            if source is SourceType.AI_SUGGESTION:
                source = SourceType.USER_EDIT
            if status is Status.MISSING:
                status = Status.UNCLEAR
            if find_vague_terms(match.quote):
                status = Status.UNCLEAR
                flags.append(Flag.VAGUE)
        else:
            upd["quote"] = upd["span"] = None
            flags = [f for f in flags if f != Flag.VAGUE]
            if status is Status.CONFIRMED and source is not SourceType.CLIENT_ANSWER:
                status = Status.UNCLEAR  # no evidence left

    upd.update(status=status, source_type=source, flags=flags, review_state=ReviewState.PENDING)
    new = rebuild(r, **upd)
    if snap(new, REQ_FIELDS) == snap(r, REQ_FIELDS):
        raise InvalidChange("Nothing changed.")
    return new


# --- question actions -----------------------------------------------------------


def _coerce(q: Question, value: object, custom: bool) -> AnswerValue:
    if custom:
        return _plain(value)
    if q.type is QuestionType.MULTIPLE_CHOICE and isinstance(value, str):
        for option in q.options:
            if option.strip().lower() == value.strip().lower():
                return option
        raise InvalidChange(f"Pick one of: {', '.join(q.options)}, or send it as a custom answer.")
    if q.type is QuestionType.YES_NO and isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("yes", "true"):
            return True
        if lowered in ("no", "false"):
            return False
    if q.type is QuestionType.NUMBER and isinstance(value, str):
        try:
            return float(value) if "." in value else int(value)
        except ValueError as exc:
            raise InvalidChange("This question needs a number.") from exc
    return _plain(value)


def _plain(value: object) -> AnswerValue:
    if isinstance(value, str):
        return " ".join(value.split())
    if value is None or isinstance(value, bool | int | float):
        return value
    raise InvalidChange("An answer must be text, a number, or yes/no.")


def answer(
    session: ProjectSession,
    qid: str,
    value: object = None,
    *,
    not_decided: bool = False,
    custom: bool = False,
) -> Outcome:
    q = find_q(session, qid)
    if q.state is QS.REMOVED:
        raise NotAllowed(f"{qid} was removed. Revert the removal to answer it.")
    if q.state is QS.HIDDEN:
        raise NotAllowed(f"{qid} is hidden: {q.hidden_reason}")
    if not not_decided and (value is None or (isinstance(value, str) and not value.strip())):
        raise InvalidChange('Give an answer, or choose "Not decided yet".')

    try:
        new_answer = Answer(
            value=None if not_decided else _coerce(q, value, custom),
            not_decided=not_decided,
            custom=custom and not not_decided,
        )
    except ValidationError as exc:
        raise InvalidChange(_first_error(exc)) from exc

    prev = q.answer
    state = QS.DEFERRED if not_decided else QS.ANSWERED
    if (
        prev is not None
        and q.state is state
        and (prev.value, prev.not_decided, prev.custom)
        == (new_answer.value, new_answer.not_decided, new_answer.custom)
    ):
        raise NotAllowed("That answer is already recorded.")

    links = _with_conflict_partners(session, q.linked_requirements)
    new_q = rebuild(q, answer=new_answer, state=state, linked_requirements=links)
    new_q = log_event(
        new_q,
        make_event(
            "answer",
            SourceType.CLIENT_ANSWER,
            field="answer",
            before=answer_label(prev) or None,
            after=answer_label(new_answer),
        ),
    )
    session = _swap_q(session, new_q)
    session, stale = _drop_stale_follow_ups(session, new_q)

    follow_ups = _follow_ups(session, new_q)
    easier = e03.easier_follow_up(
        new_q, [x.id for x in session.questions] + [f.id for f in follow_ups]
    )
    if easier is not None:
        easier = log_event(
            easier,
            make_event(
                "follow_up",
                SourceType.AI_SUGGESTION,
                actor=Actor.SYSTEM,
                note=(
                    f"Asked because the answer to {q.id} ({answer_label(new_answer)!r}) is not "
                    f"specific enough. Easier question, round {easier.follow_up_round} of "
                    f"{MAX_FOLLOW_UP_ROUND}."
                ),
            ),
        )
        follow_ups.append(easier)
    session = session.model_copy(update={"questions": [*session.questions, *follow_ups]})
    if _answer_changed(prev, new_answer) and q.decision_key:
        session = _flag_impact(session, q.decision_key, qid)

    after = json.loads(snap(new_q, Q_FIELDS))
    after["follow_ups"] = [f.id for f in follow_ups]
    if stale:
        after["stale_follow_ups"] = stale
    session, did = record_decision(
        session,
        A.ANSWER,
        qid,
        SourceType.CLIENT_ANSWER,
        before=snap(q, Q_FIELDS),
        after=json.dumps(after, sort_keys=True),
    )
    return Outcome(refresh(session, did), did)


def _clarifying_children(session: ProjectSession, qid: str) -> list[Question]:
    """The easier follow-ups asked about `qid`'s answer, and theirs in turn."""
    out: list[Question] = []
    frontier = [qid]
    while frontier:
        parent = frontier.pop()
        for x in session.questions:
            if x.parent_question_id == parent and x.follow_up_round > 0:
                out.append(x)
                frontier.append(x.id)
    return out


def _drop_stale_follow_ups(
    session: ProjectSession, q: Question
) -> tuple[ProjectSession, list[str]]:
    """A new answer replaces the one an easier follow-up was asking about: unanswered follow-ups
    to the old answer are removed (kept in history, restored if this answer is reverted)."""
    stale = [
        x.id
        for x in _clarifying_children(session, q.id)
        if x.state in (QS.OPEN, QS.DEFERRED) and x.answer is None
    ]
    if not stale:
        return session, []
    note = f"The answer to {q.id} changed, so this follow-up is no longer needed."
    qs = [
        (
            log_event(
                rebuild(x, state=QS.REMOVED, hidden_reason=None),
                make_event("remove", SourceType.CLIENT_ANSWER, actor=Actor.SYSTEM, note=note),
            )
            if x.id in stale
            else x
        )
        for x in session.questions
    ]
    return session.model_copy(update={"questions": qs}), stale


def _reopen(session: ProjectSession, ids: Iterable[str], note: str) -> ProjectSession:
    wanted = set(ids)
    qs = [
        (
            log_event(
                rebuild(x, state=QS.OPEN), make_event("restore", SourceType.USER_EDIT, note=note)
            )
            if x.id in wanted and x.state is QS.REMOVED
            else x
        )
        for x in session.questions
    ]
    return session.model_copy(update={"questions": qs})


def new_clarifying_follow_ups(session: ProjectSession, decision_id: str | None) -> list[Question]:
    """The easier follow-ups a decision just asked that are still untouched (open, unanswered)."""
    d = next((x for x in session.decisions if x.id == decision_id), None)
    if d is None:
        return []
    ids = set(_after(d).get("follow_ups", []))
    return [
        q
        for q in session.questions
        if q.id in ids and q.follow_up_round > 0 and q.state is QS.OPEN and q.answer is None
    ]


def reword_follow_up(
    session: ProjectSession, draft: Question, reworded: Question
) -> ProjectSession:
    """Swap a code-written follow-up for the AI's clearer wording, but only if nobody touched it
    meanwhile. Wording only: not a decision, so it is logged on the question, not as a Decision."""
    current = next((q for q in session.questions if q.id == draft.id), None)
    if current is None or snap(current, Q_FIELDS) != snap(draft, Q_FIELDS) or reworded == draft:
        return session
    new = log_event(
        rebuild(reworded, history=current.history),
        make_event(
            "reworded",
            SourceType.AI_SUGGESTION,
            actor=Actor.SYSTEM,
            field="text",
            before=current.text,
            after=reworded.text,
            note="The AI reworded the easier follow-up that code decided to ask.",
        ),
    )
    return refresh(_swap_q(session, new))


def _answer_changed(prev: Answer | None, new: Answer | None) -> bool:
    """A real earlier answer that is now different (or withdrawn). First answers are not changes."""
    if prev is None or prev.not_decided:
        return False
    return new is None or new.not_decided or new.value != prev.value


def _with_conflict_partners(session: ProjectSession, links: list[str]) -> list[str]:
    """Items in one conflict are about the same decision: an answer settles all of them."""
    out = list(links)
    for c in session.conflicts:
        if not c.resolved and set(c.item_ids) & set(links):
            out += [i for i in c.item_ids if i.startswith("REQ-") and i not in out]
    return out


def _follow_ups(session: ProjectSession, q: Question) -> list[Question]:
    """Follow-ups come only from recorded answers: if the chosen value opens decisions that the
    dependency map can phrase (e.g. ordering == online -> payment_model), ask them next."""
    if not q.decision_key or q.answer is None or q.answer.not_decided or q.answer.custom:
        return []
    chosen = e08.resolve_value(q.decision_key, q.answer.value)
    if chosen is None:
        return []
    asked = {x.decision_key for x in session.questions if x.state is not QS.REMOVED}
    ids = [x.id for x in session.questions]
    area = q.decision_area or FALLBACK_AREA
    out: list[Question] = []
    for node in e08.load_map():
        if node.condition != (q.decision_key, chosen):
            continue
        for key in node.affects:
            text, values = e08.decision_question(key), e08.decision_values(key)
            if key in asked or not text or len(values) < 2:
                continue
            qid = next_id("Q", ids)
            ids.append(qid)
            asked.add(key)
            out.append(
                Question(
                    id=qid,
                    text=text,
                    type=QuestionType.MULTIPLE_CHOICE,
                    options=[value_label(v) for v in values],
                    decision_area=area,
                    decision_key=key,
                    source_type=SourceType.AI_SUGGESTION,
                    parent_question_id=q.id,
                    impact=q.impact,
                    risk=q.risk,
                    effort=1,
                    history=[
                        make_event(
                            "follow_up",
                            SourceType.AI_SUGGESTION,
                            actor=Actor.SYSTEM,
                            note=f"Asked because {q.id} was answered {answer_label(q.answer)!r}.",
                        )
                    ],
                )
            )
    return out


def _flag_impact(session: ProjectSession, changed_key: str, qid: str) -> ProjectSession:
    """E08 impact flags: items resting on answers to dependent decisions are flagged for review.
    Flags only: nothing is removed or rewritten."""
    affected = set(e08.impact_flags(changed_key))
    dependent_qs = {
        q.id
        for q in session.questions
        if q.decision_key in affected and q.answer is not None and not q.answer.not_decided
    }
    reqs = []
    for r in session.requirements:
        if r.review_state is not ReviewState.REJECTED and dependent_qs & set(r.linked_questions):
            flags = r.flags if Flag.IMPACT_REVIEW in r.flags else [*r.flags, Flag.IMPACT_REVIEW]
            r = rebuild(r, flags=flags, review_state=ReviewState.REVIEW_NEEDED)
            r = log_event(
                r,
                make_event(
                    "impact_review",
                    SourceType.CLIENT_ANSWER,
                    actor=Actor.SYSTEM,
                    note=f"The answer to {qid} ({changed_key}) changed. Re-check this item.",
                ),
            )
        reqs.append(r)
    return session.model_copy(update={"requirements": reqs})


def defer_question(session: ProjectSession, qid: str) -> Outcome:
    q = find_q(session, qid)
    if q.state is not QS.OPEN:
        raise NotAllowed(f"Only open questions can be deferred; {qid} is {q.state.value}.")
    new = log_event(rebuild(q, state=QS.DEFERRED), make_event("defer", SourceType.USER_EDIT))
    return _question_decision(session, q, new, A.DEFER, "Question deferred.")


def remove_question(session: ProjectSession, qid: str) -> Outcome:
    q = find_q(session, qid)
    if q.state is QS.REMOVED:
        raise NotAllowed(f"{qid} is already removed.")
    new = log_event(
        rebuild(q, state=QS.REMOVED, hidden_reason=None), make_event("remove", SourceType.USER_EDIT)
    )
    return _question_decision(session, q, new, A.REJECT, "Question removed (kept in history).")


def edit_question(session: ProjectSession, qid: str, changes: QuestionChanges) -> Outcome:
    q = find_q(session, qid)
    if q.state is QS.REMOVED:
        raise NotAllowed(f"{qid} was removed. Revert the removal to edit it.")
    fields = changes.model_fields_set
    if not fields:
        raise InvalidChange("Nothing to change.")
    if q.answer is not None and fields & {"type", "options"}:
        raise NotAllowed(f"{qid} already has an answer. Its type and options cannot change.")
    upd: dict[str, Any] = {
        k: getattr(changes, k) for k in fields if getattr(changes, k) is not None
    }
    if "options" in upd:
        upd["options"] = list(dict.fromkeys(o.strip() for o in upd["options"] if o.strip()))
    if "type" in upd and upd["type"] is not QuestionType.MULTIPLE_CHOICE:
        upd["options"] = []
    if "linked_requirements" in upd:
        _check_links(session, upd["linked_requirements"])
    if "decision_area" in upd:
        upd["decision_area"] = _area(upd["decision_area"])
    if "text" in upd and upd["text"] != q.text:
        # A reworded question: the AI's explanation, suggestion and notes may no longer fit it.
        upd.update(explanation=None, suggested_answer=None, suggestion_basis=None, option_notes={})
    elif {"type", "options"} & set(upd):
        qtype, options = upd.get("type", q.type), upd.get("options", q.options)
        if q.suggested_answer is not None:
            upd["suggested_answer"] = normalise_suggestion(qtype, options, q.suggested_answer)
            if upd["suggested_answer"] is None:
                upd["suggestion_basis"] = None
        keep = note_keys(qtype, options)
        upd["option_notes"] = {k: v for k, v in q.option_notes.items() if k in keep}
    if upd.get("type", q.type) is not QuestionType.YES_NO:
        upd["proposes"] = None
    new = rebuild(q, **upd)
    if snap(new, Q_FIELDS) == snap(q, Q_FIELDS):
        raise InvalidChange("Nothing changed.")
    new = log_event(new, make_event("edit", SourceType.USER_EDIT, note=", ".join(sorted(upd))))
    return _question_decision(session, q, new, A.EDIT, "Question edited.")


def add_question(session: ProjectSession, draft: QuestionDraft) -> Outcome:
    _check_links(session, draft.linked_requirements)
    key = draft.decision_key
    if key is not None and key not in e08.known_decisions():
        raise InvalidChange(f"Unknown decision key: {key!r}.")
    options = list(dict.fromkeys(o.strip() for o in draft.options if o.strip()))
    if draft.type is not QuestionType.MULTIPLE_CHOICE:
        options = []
    qid = next_id("Q", [q.id for q in session.questions])
    try:
        q = Question(
            id=qid,
            text=draft.text.strip(),
            type=draft.type,
            options=options,
            linked_requirements=list(dict.fromkeys(draft.linked_requirements)),
            decision_area=_area(draft.decision_area) if draft.decision_area else None,
            decision_key=key,
            source_type=SourceType.USER_EDIT,
            impact=draft.impact,
            risk=draft.risk,
            effort=draft.effort,
            history=[make_event("add", SourceType.USER_EDIT)],
        )
    except ValidationError as exc:
        raise InvalidChange(_first_error(exc)) from exc
    session = session.model_copy(update={"questions": [*session.questions, q]})
    session, did = record_decision(
        session,
        A.EDIT,
        qid,
        SourceType.USER_EDIT,
        before=None,
        after=snap(q, Q_FIELDS),
        note="Question added.",
    )
    return Outcome(refresh(session, did), did)


def _question_decision(
    session: ProjectSession, old: Question, new: Question, action: DecisionAction, note: str
) -> Outcome:
    session = _swap_q(session, new)
    session, did = record_decision(
        session,
        action,
        old.id,
        SourceType.USER_EDIT,
        before=snap(old, Q_FIELDS),
        after=snap(new, Q_FIELDS),
        note=note,
    )
    return Outcome(refresh(session, did), did)


def _check_links(session: ProjectSession, links: Iterable[str]) -> None:
    known = {r.id for r in session.requirements}
    unknown = [i for i in links if i not in known]
    if unknown:
        raise InvalidChange(f"Unknown requirement ids: {', '.join(unknown)}.")


def _area(value: str) -> str:
    area = normalise_area(value)
    if area is None:
        raise InvalidChange(f"Unknown decision area: {value!r}.")
    return area


# --- revert ---------------------------------------------------------------------


def revert(session: ProjectSession, decision_id: str) -> Outcome:
    """Undo one decision by restoring the item's earlier state. History is kept: the revert is a
    new Decision, and the item's history gains an event instead of losing one."""
    decisions = session.decisions
    index = next((i for i, d in enumerate(decisions) if d.id == decision_id), None)
    if index is None:
        raise UnknownTarget(f"No decision {decision_id} in this session.")
    d = decisions[index]
    if d.reverts is not None:
        raise NotAllowed(f"{d.id} is itself a revert. Make a new decision instead.")
    reverted = {x.reverts for x in decisions if x.reverts}
    if d.id in reverted:
        raise NotAllowed(f"{d.id} was already reverted.")
    later = [
        x
        for x in decisions[index + 1 :]
        if x.target_id == d.target_id and x.reverts is None and x.id not in reverted
    ]
    if later:
        raise NotAllowed(f"{later[-1].id} changed {d.target_id} later. Revert it first.")

    event = make_event("revert", SourceType.USER_EDIT, note=f"Reverted {d.id} ({d.action.value}).")
    after = _after(d)
    if d.target_id.startswith(("SCN-", "CNF-")):
        current = d.after
        session = _restore_other(session, d)
    elif d.target_id.startswith("REQ-"):
        r = find_req(session, d.target_id)
        fields = {k: v for k, v in load_snap(d.before).items() if k in REQ_FIELDS}
        restored = log_event(rebuild(r, **fields), event)
        session = _swap_req(session, restored)
        current = snap(r, REQ_FIELDS)
    else:
        q = find_q(session, d.target_id)
        current = snap(q, Q_FIELDS)
        if d.before is None:  # the question was added: reverting removes it (kept in history)
            restored_q = rebuild(q, state=QS.REMOVED, hidden_reason=None)
        else:
            fields = {k: v for k, v in load_snap(d.before).items() if k in Q_FIELDS}
            restored_q = rebuild(q, **fields)
        session = _swap_q(session, log_event(restored_q, event))
        if d.action is A.ANSWER:
            if _answer_changed(q.answer, restored_q.answer) and q.decision_key:
                session = _flag_impact(session, q.decision_key, q.id)
    if after.get("reading"):
        session = session.model_copy(
            update={
                "interpretations": [
                    (
                        i.model_copy(
                            update={
                                "chosen_option_id": None,
                                "source_type": SourceType.AI_SUGGESTION,
                            }
                        )
                        if i.requirement_id == d.target_id
                        else i
                    )
                    for i in session.interpretations
                ]
            }
        )
    session = _remove_follow_ups(session, d)
    if after.get("stale_follow_ups"):
        session = _reopen(session, after["stale_follow_ups"], f"Its answer ({d.id}) was reverted.")

    session, did = record_decision(
        session,
        d.action,
        d.target_id,
        SourceType.USER_EDIT,
        before=current,
        after=d.before,
        note=f"Reverted {d.id}.",
        reverts=d.id,
    )
    return Outcome(refresh(session, did), did)


def load_snap(snapshot: str | None) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(snapshot) if snapshot else {}
    return data


def _after(d: Decision) -> dict[str, Any]:
    return load_snap(d.after) if d.after and d.after.startswith("{") else {}


def _restore_other(session: ProjectSession, d: Decision) -> ProjectSession:
    """Undo a scenario choice (SCN) or a conflict dismissal (CNF)."""
    before = load_snap(d.before)
    if d.target_id.startswith("SCN-"):
        scenarios = [rebuild(s, **before) if s.id == d.target_id else s for s in session.scenarios]
        return session.model_copy(update={"scenarios": scenarios})
    conflicts = [
        (
            c.model_copy(update={"resolved": False, "resolution_decision_id": None})
            if c.id == d.target_id
            else c
        )
        for c in session.conflicts
    ]
    return session.model_copy(update={"conflicts": conflicts})


def _remove_follow_ups(session: ProjectSession, d: Decision) -> ProjectSession:
    ids = set(_after(d).get("follow_ups", []))
    if not ids:
        return session
    qs = []
    for q in session.questions:
        if q.id in ids and q.state is not QS.REMOVED:
            q = log_event(
                rebuild(q, state=QS.REMOVED, hidden_reason=None),
                make_event(
                    "remove", SourceType.USER_EDIT, note=f"Its answer ({d.id}) was reverted."
                ),
            )
        qs.append(q)
    return session.model_copy(update={"questions": qs})


# --- refresh: everything derived from the decisions -----------------------------


def refresh(session: ProjectSession, decision_id: str | None = None) -> ProjectSession:
    """Re-derive hidden questions, answer-confirmed items, conflicts, ranking and the lock,
    then re-validate the whole session. Raises InvalidChange instead of storing a broken state."""
    questions = sync_hidden(session.questions)
    requirements = sync_links(session.requirements, questions)
    session = session.model_copy(update={"questions": questions, "requirements": requirements})
    session = apply_answers(session)
    session = sync_conflicts(session, decision_id)
    questions = e04.rank(e04.with_dependents(session.questions, e08.dependents))
    session = session.model_copy(
        update={
            "questions": questions,
            "lock": e09.build_lock(session.requirements, session.scenarios),
        }
    )
    try:
        return ProjectSession.model_validate(session.model_dump())
    except ValidationError as exc:
        raise InvalidChange(f"Refused: {_first_error(exc)}") from exc


def sync_hidden(questions: Sequence[Question]) -> list[Question]:
    """Hide questions an answer made irrelevant (with the reason); un-hide them when it changes."""
    current = list(questions)
    for _ in range(5):  # settles in one or two passes; the bound guards against cycles
        decided: dict[str, Question] = {}
        for q in current:
            if _real_answer(q) and q.decision_key and q.answer and not q.answer.custom:
                for key in e08.irrelevant_after(q.decision_key, q.answer.value):
                    decided.setdefault(key, q)
        updated = [_hide_or_show(q, decided) for q in current]
        if [snap(q, Q_FIELDS) for q in updated] == [snap(q, Q_FIELDS) for q in current]:
            return updated
        current = updated
    return current


def _hide_or_show(q: Question, decided: dict[str, Question]) -> Question:
    source = decided.get(q.decision_key or "")
    if source is not None and q.state in (QS.OPEN, QS.DEFERRED, QS.ANSWERED):
        reason = (
            f'Not needed: {source.id} "{source.text}" was answered '
            f'"{answer_label(source.answer)}".'
        )
        return log_event(
            rebuild(q, state=QS.HIDDEN, hidden_reason=reason),
            make_event("hidden", SourceType.CLIENT_ANSWER, actor=Actor.SYSTEM, note=reason),
        )
    if source is None and q.state is QS.HIDDEN:
        if q.answer is None:
            state = QS.OPEN
        else:
            state = QS.DEFERRED if q.answer.not_decided else QS.ANSWERED
        return log_event(
            rebuild(q, state=state, hidden_reason=None),
            make_event(
                "shown",
                SourceType.CLIENT_ANSWER,
                actor=Actor.SYSTEM,
                note="The answer that hid it changed.",
            ),
        )
    return q


def sync_links(
    requirements: Sequence[RequirementRecord], questions: Sequence[Question]
) -> list[RequirementRecord]:
    """Make each item's linked_questions match the questions that link to it."""
    out = []
    for r in requirements:
        wanted = [q.id for q in questions if r.id in q.linked_requirements]
        kept = [i for i in r.linked_questions if i in wanted]
        links = kept + [i for i in wanted if i not in kept]
        out.append(
            r if links == r.linked_questions else r.model_copy(update={"linked_questions": links})
        )
    return out


def _pre_answer(r: RequirementRecord) -> dict[str, Any] | None:
    for event in reversed(r.history):
        if event.action == EV_CONFIRMED_BY_ANSWER and event.note:
            return load_snap(event.note)
    return None


def shown_answer(q: Question) -> str:
    """The answer as the brief should read it. A yes/no follow-up that proposed a value reads as
    that value ("Yes" to 'Shall we go with "Pickup only"?' is "Pickup only")."""
    a = q.answer
    if q.proposes and a is not None and not a.not_decided and not a.custom:
        return q.proposes if a.value is True else f"Not {q.proposes}"
    return answer_label(a)


def answer_topic(q: Question) -> str | None:
    """A short name for what a question settles, e.g. "Payment model" or "Timeline"."""
    if q.decision_key:
        label = e08.known_decisions().get(q.decision_key)
        if label:
            return label[:1].upper() + label[1:]
    labels = {a.key: a.label for a in load_areas()}
    return labels.get(q.decision_area or "")


def answer_text(base: str | None, answered: Sequence[Question], area: str) -> str:
    """The item's text once client answers settle it. Short and readable: the answers, not the
    questions. An item quoted from the request keeps its own words first, so the request's
    wording and the client's answer are both visible (never silently swapped).

    "The website should look modern. Client answer: Elegant and classic."
    "Scope: Sell products online (goal); 1 to 5 pages (number of pages)."
    """
    label = {a.key: a.label for a in load_areas()}.get(area, area.replace("_", " ").capitalize())
    if len(answered) == 1 and answered[0].decision_key:
        label = answer_topic(answered[0]) or label  # "Payment model: Online", not the area
    parts = []
    for q in answered:
        value = shown_answer(q)
        topic = answer_topic(q)
        several = len(answered) > 1
        parts.append(
            f"{value} ({topic.lower()})" if several and topic and topic != label else value
        )
    joined = "; ".join(dict.fromkeys(parts))
    if base:
        return f"{base.strip().rstrip('.')}. Client answer: {joined}."
    return f"{label}: {joined}."


def _clarified(answered: Sequence[Question]) -> list[Question]:
    """The answers an item should read as. A vague answer ("not sure, maybe later") that an
    easier follow-up made specific ("Under ₹50,000") is replaced by that follow-up's answer, so
    the brief does not list both. The vague answer stays in the question's own history and in the
    item's evidence ("Client answer to Q-001, Q-019"); nothing is deleted."""
    return [
        q
        for q in answered
        if e03.answer_gap(q) is None
        or not any(c.parent_question_id == q.id and c.follow_up_round > 0 for c in answered)
    ] or list(answered)


def apply_answers(session: ProjectSession) -> ProjectSession:
    by_id = {q.id: q for q in session.questions}
    out = []
    for r in session.requirements:
        if r.review_state is not ReviewState.REJECTED:
            r = _apply_to(r, by_id)
        out.append(r)
    return session.model_copy(update={"requirements": out})


def _apply_to(r: RequirementRecord, by_id: dict[str, Question]) -> RequirementRecord:
    live = [
        by_id[i]
        for i in r.linked_questions
        if i in by_id and by_id[i].state not in (QS.HIDDEN, QS.REMOVED)
    ]
    answered = [q for q in live if _real_answer(q)]
    by_answer = r.status is Status.CONFIRMED and r.source_type is SourceType.CLIENT_ANSWER
    pre = _pre_answer(r) if by_answer else None
    pool = list(by_id.values())
    vague = [q for q in answered if not e03.settled(q, pool)]

    if live and len(answered) == len(live) and not vague:
        answered = _clarified(answered)
        if by_answer:
            base = pre["text"] if pre and r.quote else None
            text = answer_text(base, answered, r.decision_area)
            if text == r.text:
                return r
            return log_event(
                rebuild(r, text=text),
                make_event(
                    "answer_updated",
                    SourceType.CLIENT_ANSWER,
                    actor=Actor.SYSTEM,
                    field="text",
                    before=r.text,
                    after=text,
                ),
            )
        snapshot = snap(r, PRE_ANSWER_FIELDS)
        flags = [f for f in r.flags if f not in (Flag.VAGUE, Flag.CONFLICT)]
        review = ReviewState.REVIEW_NEEDED if Flag.IMPACT_REVIEW in flags else ReviewState.APPROVED
        text = answer_text(r.text if r.quote else None, answered, r.decision_area)
        return log_event(
            rebuild(
                r,
                status=Status.CONFIRMED,
                source_type=SourceType.CLIENT_ANSWER,
                text=text,
                open_detail=None,
                review_state=review,
                flags=flags,
            ),
            make_event(
                EV_CONFIRMED_BY_ANSWER,
                SourceType.CLIENT_ANSWER,
                actor=Actor.SYSTEM,
                field="status",
                before=r.status.value,
                after=Status.CONFIRMED.value,
                note=snapshot,
            ),
        )

    if by_answer:  # its answer was withdrawn, reverted or made irrelevant: back to open
        restore = pre or {
            "text": r.text,
            "status": Status.UNCLEAR if r.quote else Status.MISSING,
            "source_type": SourceType.CLIENT_QUOTE if r.quote else SourceType.AI_SUGGESTION,
            "open_detail": None,
            "review_state": ReviewState.PENDING,
            "flags": [],
        }
        restore = dict(restore)
        if Flag.IMPACT_REVIEW in r.flags and Flag.IMPACT_REVIEW not in restore["flags"]:
            restore["flags"] = [*restore["flags"], Flag.IMPACT_REVIEW]
        return log_event(
            rebuild(r, **restore),
            make_event(
                "unconfirmed",
                SourceType.CLIENT_ANSWER,
                actor=Actor.SYSTEM,
                field="status",
                before=r.status.value,
                after=str(restore["status"]),
                note="Its question no longer has a client answer.",
            ),
        )
    return r


def _dismissals(session: ProjectSession) -> dict[str, str]:
    """Conflict id -> the live (not reverted) decision that dismissed it."""
    reverted = {d.reverts for d in session.decisions if d.reverts}
    return {
        d.target_id: d.id
        for d in session.decisions
        if d.target_id.startswith("CNF-") and d.reverts is None and d.id not in reverted
    }


def answer_contradictions(session: ProjectSession) -> dict[tuple[str, str], str]:
    """(question id, item id) -> description, for every recorded answer that contradicts a live
    item's quote (Improvement 3):
    - the answer uses the opposite of the item's own wording ("modern" in the request, "classic"
      in the answer). Checked for the items the question is about and items in the same area.
      Both are kept; a person decides which one holds;
    - the answer picks a different value of a decision the item's wording already settles
      (e.g. "pay in person" vs an item that says "checkout"). Items the question is about are
      skipped here: the answer is their clarification, not a contradiction."""
    out: dict[tuple[str, str], str] = {}
    live = [
        r for r in session.requirements if r.quote and r.review_state is not ReviewState.REJECTED
    ]
    for q in session.questions:
        if not (_real_answer(q) and q.answer is not None):
            continue
        said = answer_label(q.answer)
        for r in live:
            if r.quote is None:
                continue
            if r.id in q.linked_requirements or r.decision_area == q.decision_area:
                pair = e08.opposite_terms(r.quote, said)
                if pair:
                    out[(q.id, r.id)] = (
                        f'The request says "{pair[0]}" ({r.id}), but the answer to {q.id} says '
                        f'"{pair[1]}". These may not mean the same thing, so both are kept: '
                        "confirm which one the client wants."
                    )
                    continue
            if r.id in q.linked_requirements or not q.decision_key:
                continue
            for hit in e08.signal_hits(r.quote):
                if e08.answer_conflicts(q.decision_key, q.answer.value, hit):
                    out[(q.id, r.id)] = (
                        f'The answer to {q.id} ("{answer_label(q.answer)}") contradicts '
                        f'{r.id}, which says "{hit.phrase}".'
                    )
                    break
    return out


def sync_conflicts(session: ProjectSession, decision_id: str | None) -> ProjectSession:
    """Re-derive every conflict. Nothing is deleted: a conflict that no longer holds is marked
    resolved, and reopens if it comes back.
    - Request conflicts (items only): settled when fewer than two items are still live, or every
      live item was Confirmed by a client answer.
    - Answer conflicts (a question + an item): hold while the answer contradicts the item.
    - Any conflict a person dismissed (a live decision on the CNF) stays resolved."""
    reqs = {r.id: r for r in session.requirements}
    dismissed = _dismissals(session)
    wanted = answer_contradictions(session)
    conflicts: list[Conflict] = []

    def settle(c: Conflict, settled: bool) -> Conflict:
        by: str | None
        if c.id in dismissed:
            settled, by = True, dismissed[c.id]
        else:
            by = decision_id if settled else None
        if settled == c.resolved and (not settled or c.resolution_decision_id):
            return c
        return c.model_copy(update={"resolved": settled, "resolution_decision_id": by})

    for c in session.conflicts:
        questions = [i for i in c.item_ids if i.startswith("Q-")]
        if questions:
            items = [i for i in c.item_ids if i.startswith("REQ-")]
            holds = any((questions[0], i) in wanted for i in items)
            for i in items:
                wanted.pop((questions[0], i), None)
            conflicts.append(settle(c, not holds))
            continue
        live = [
            reqs[i]
            for i in c.item_ids
            if i in reqs and reqs[i].review_state is not ReviewState.REJECTED
        ]
        settled = len(live) < 2 or all(
            r.status is Status.CONFIRMED and r.source_type is SourceType.CLIENT_ANSWER for r in live
        )
        conflicts.append(settle(c, settled))

    ids = [c.id for c in conflicts]
    for (qid, rid), description in wanted.items():
        cid = next_id("CNF", ids)
        ids.append(cid)
        conflicts.append(Conflict(id=cid, item_ids=[qid, rid], description=description))

    in_open = {i for c in conflicts if not c.resolved for i in c.item_ids}
    requirements = []
    for r in session.requirements:
        has = Flag.CONFLICT in r.flags
        if r.id in in_open and not has:
            r = r.model_copy(update={"flags": [*r.flags, Flag.CONFLICT]})
        elif r.id not in in_open and has:
            r = r.model_copy(update={"flags": [f for f in r.flags if f != Flag.CONFLICT]})
        requirements.append(r)
    return session.model_copy(update={"conflicts": conflicts, "requirements": requirements})


def dismiss_conflict(session: ProjectSession, conflict_id: str, note: str | None = None) -> Outcome:
    """A person decides the items are compatible (e.g. a false alarm). Recorded and reversible."""
    conflict = next((c for c in session.conflicts if c.id == conflict_id), None)
    if conflict is None:
        raise UnknownTarget(f"No conflict {conflict_id} in this session.")
    if conflict.resolved:
        raise NotAllowed(f"{conflict_id} is already resolved.")
    before = json.dumps({"resolved": False}, sort_keys=True)
    session, did = record_decision(
        session,
        A.APPROVE,
        conflict_id,
        SourceType.USER_EDIT,
        before=before,
        after=json.dumps({"resolved": True}, sort_keys=True),
        note=note or "Conflict dismissed: the items can both hold.",
    )
    return Outcome(refresh(session, did), did)
