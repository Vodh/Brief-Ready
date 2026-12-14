"""E10: project plan & deliverable generator.

Renders templates/brief.md.j2 from the validated registry ONLY. Unresolved fields read
"To be confirmed". Items fill the brief only from evidence that rule 4 allows: a validated
client quote, a client answer, or an approved user edit. No LLM is used here yet: the optional
"rephrase into checklist wording" step is not built, so the checklist keeps the registry text.

The output is Markdown text, not HTML. The UI must escape it when rendering.
"""

import re
from dataclasses import dataclass
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from backend.clarification_engine.e03_question_form import (
    covering_question,
    detect_project_types,
    load_project_types,
)
from backend.decision_engine.e07_decisions import answer_label
from backend.decision_engine.e08_dependencies import load_opposites, one_typo
from backend.decision_engine.e09_semantic_lock import build_lock
from backend.requirement_engine.e01_extraction import DecisionArea, load_areas, load_vague_groups
from backend.requirement_engine.e04_ranking import rank
from backend.shared.models.enums import (
    Category,
    Flag,
    QuestionState,
    QuestionType,
    ReviewState,
    SourceType,
    Status,
)
from backend.shared.models.question import Question
from backend.shared.models.requirement import RequirementRecord
from backend.shared.models.session import ProjectSession
from backend.shared.paths import TEMPLATES_DIR

TEMPLATES = TEMPLATES_DIR
TBC = "To be confirmed"
SUMMARY_AREAS = [
    "goal",
    "deliverables",
    "scope",
    "users_and_stakeholders",
    "timeline",
    "budget_and_resources",
    "responsibilities",
    "definition_of_done",
]

_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=False,  # Markdown output; escaped by the UI on render
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)


def md_cell(value: object) -> str:
    """Make text safe inside a Markdown table cell."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ").strip()


def md_quote(text: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in text.splitlines())


_env.filters["cell"] = md_cell
_env.filters["blockquote"] = md_quote


@dataclass(frozen=True)
class Brief:
    markdown: str
    data: dict[str, Any]


def usable(r: RequirementRecord) -> bool:
    """May this item fill the implementation brief? (rule 4) Not while it is in an open conflict:
    ask, don't guess."""
    if r.status is not Status.CONFIRMED or r.review_state is ReviewState.REJECTED:
        return False
    if Flag.CONFLICT in r.flags:
        return False
    if r.source_type is SourceType.USER_EDIT:
        return r.review_state is ReviewState.APPROVED
    return r.source_type in (SourceType.CLIENT_QUOTE, SourceType.CLIENT_ANSWER)


def evidence_of(r: RequirementRecord) -> str:
    if r.quote:
        return f'"{r.quote}"'
    if r.source_type is SourceType.CLIENT_ANSWER and r.linked_questions:
        return "Client answer to " + ", ".join(r.linked_questions)
    return "None"


STAGE = {
    SourceType.CLIENT_QUOTE: "Stated in the request",
    SourceType.CLIENT_ANSWER: "Settled by a client answer",
    SourceType.USER_EDIT: "Edited by you",
    SourceType.AI_SUGGESTION: "AI suggestion",
}
SIGN_OFF = {
    ReviewState.APPROVED: "Approved",
    ReviewState.PENDING: "Not signed off yet",
    ReviewState.REJECTED: "Rejected",
    ReviewState.DEFERRED: "Decide later",
    ReviewState.REVIEW_NEEDED: "Needs review",
}


def stage_of(r: RequirementRecord) -> str:
    """Where the item stands against the request. Kept apart from sign-off on purpose: an item
    can be stated in the request and still not be approved by you."""
    if r.status is Status.CONFIRMED:
        return STAGE[r.source_type]
    return "Unclear" if r.status is Status.UNCLEAR else "Missing"


def sign_off_of(r: RequirementRecord) -> str:
    if Flag.CONFLICT in r.flags and r.review_state is not ReviewState.REJECTED:
        return "Conflict: needs a decision"
    if r.status is not Status.CONFIRMED and r.review_state is ReviewState.PENDING:
        return "Waiting for an answer"
    return SIGN_OFF[r.review_state]


def lock_bucket(r: RequirementRecord) -> str:
    if Flag.CONFLICT in r.flags:
        return "Conflict to resolve"
    if r.review_state is ReviewState.REVIEW_NEEDED:
        return "Needs review"
    if r.review_state is ReviewState.DEFERRED:
        return "Decide later"
    if r.status is Status.MISSING:
        return "Missing"
    if r.status is Status.UNCLEAR:
        return "Unclear"
    return "Not signed off yet"


ANSWER_MARK = ". Client answer: "


def _summary_value(r: RequirementRecord, area_label: str) -> str:
    """What is agreed, in a few words: the client's answer rather than the whole sentence, with
    the request's own wording kept beside it when the answer settled a quoted item."""
    text = r.text.strip().rstrip(".")
    if r.source_type is SourceType.CLIENT_ANSWER and r.quote and ANSWER_MARK in text:
        return f'{text.split(ANSWER_MARK, 1)[1]} (the request said "{r.quote}")'
    return _drop_topic(text, area_label)


def _drop_topic(text: str, row_label: str) -> str:
    """ "Budget: $3,000" in the "Budget & resources" row reads as "$3,000": the row already
    names the topic. A topic the row does not name is kept ("Number of pages: 5" under Scope)."""
    topic, sep, rest = text.partition(": ")
    if not sep or not rest:
        return text
    row_words = set(re.findall(r"[a-z]+", row_label.lower()))
    first = (re.findall(r"[a-z]+", topic.lower()) or [""])[0]
    named = topic.lower() == row_label.lower() or first.rstrip("s") in {
        w.rstrip("s") for w in row_words
    }
    return rest if named else text


# Input hints that help on the form but read as noise in a brief: "(YYYY-MM-DD)", "(e.g., ...)".
_HINT_RE = re.compile(
    r"\s*\((?:YYYY-MM-DD|DD/MM/YYYY|MM/DD/YYYY|e\.g\.[^)]*|for example[^)]*)\)", re.I
)


def brief_question_text(text: str) -> str:
    return _HINT_RE.sub("", text).strip()


def _open_question_for(r: RequirementRecord, areas: dict[str, DecisionArea]) -> str:
    if r.quote:
        return f'What exactly does "{r.quote}" mean for this project?'
    area = areas.get(r.decision_area)
    if area is not None:
        return area.simple_question or area.question
    return f"Can you confirm or correct this: {r.text.rstrip('.')}?"


def _type_parts(
    session: ProjectSession,
) -> tuple[list[str], list[str], list[dict[str, str]], list[str], set[str]]:
    """Checklist lines, "not included" lines and still-open parts for the request's project
    type(s), the type labels, and the ids of the answers used. Only answered questions add to
    the checklist (rule 4)."""
    types = detect_project_types(session.original_text)
    used: set[str] = set()
    included: list[str] = []
    excluded: list[str] = []
    to_confirm: list[dict[str, str]] = []
    for t in types:
        for p in t.parts:
            q = covering_question(p, session.questions)
            if q is None or q.state is not QuestionState.ANSWERED or q.answer is None:
                where = (
                    f"ask {q.id}"
                    if q is not None and q.state in (QuestionState.OPEN, QuestionState.DEFERRED)
                    else "not asked yet"
                )
                to_confirm.append({"label": p.checklist, "where": where})
                continue
            if q.answer.not_decided:
                to_confirm.append({"label": p.checklist, "where": f"{q.id}: not decided yet"})
                continue
            said = answer_label(q.answer)
            used.add(q.id)
            negative = said.lower() == "no" or said.lower().startswith("no ")
            if negative and (p.no_means_excluded or q.type is not QuestionType.YES_NO):
                excluded.append(f"{p.checklist} (client answer to {q.id}: {said})")
            elif q.type is QuestionType.YES_NO:
                included.append(f"{p.checklist} (client answer to {q.id})")
            else:
                included.append(f"{p.checklist}: {said} (client answer to {q.id})")
    return included, excluded, to_confirm, [t.label for t in types], used


_WORD_RE = re.compile(r"[a-z]+")


def _vocabulary(session: ProjectSession) -> set[str]:
    """Words BriefReady knows for this session: the request, the questions and their options,
    and the knowledge files. Used only to spot likely typos, never to change an answer."""
    texts = [session.original_text]
    for q in session.questions:
        texts.append(q.text)
        texts.extend(q.options)
    for a in load_areas():
        texts.extend(a.options)
    for g in load_vague_groups():
        texts.extend(g.terms)
    for pair in load_opposites():
        texts.extend(pair.a + pair.b)
    for t in load_project_types():
        for p in t.parts:
            texts.append(p.checklist)
            texts.extend(p.options)
    return {w for t in texts for w in _WORD_RE.findall(t.lower())}


def _plural_pair(a: str, b: str) -> bool:
    return a in (b + "s", b + "es") or b in (a + "s", a + "es")


def possible_typos(session: ProjectSession) -> list[dict[str, str]]:
    """Words in typed answers that are one letter away from a known word ("clasic" ->
    "classic"). Shown as a hint so the person can fix the answer; the answer itself is the
    client's words and is never corrected here."""
    vocab = _vocabulary(session)
    long_vocab = sorted(w for w in vocab if len(w) >= 5)
    hints: list[dict[str, str]] = []
    for q in session.questions:
        a = q.answer
        if q.state is not QuestionState.ANSWERED or a is None or a.not_decided:
            continue
        if not (a.custom or q.type is QuestionType.TEXT) or not isinstance(a.value, str):
            continue
        for word in dict.fromkeys(_WORD_RE.findall(a.value.lower())):
            if len(word) < 5 or word in vocab:
                continue
            near = [v for v in long_vocab if one_typo(word, v) and not _plural_pair(word, v)]
            if near:
                hints.append({"question_id": q.id, "word": word, "suggestion": near[0]})
    return hints


def _shown_elsewhere(q: Question, reqs: list[RequirementRecord], used_by_parts: set[str]) -> bool:
    """Is this answer already visible in the Requirements table or the checklist?"""
    if q.id in used_by_parts:
        return True
    return any(
        q.id in r.linked_questions and r.source_type is SourceType.CLIENT_ANSWER for r in reqs
    )


def _part_repeats(r: RequirementRecord, questions: list[Question], used_by_parts: set[str]) -> bool:
    """Is this item only an answer that a project-type part already lists in the checklist?
    ("Payment model: Online" next to "Payment: Online (client answer to Q-002)".) Items with
    the client's own words keep their line: the quote is not in the part line."""
    if r.quote or r.source_type is not SourceType.CLIENT_ANSWER:
        return False
    by_id = {q.id: q for q in questions}
    answered = [
        i
        for i in r.linked_questions
        if i in by_id and by_id[i].state is QuestionState.ANSWERED and by_id[i].answer is not None
    ]
    return bool(answered) and all(i in used_by_parts for i in answered)


def brief_data(session: ProjectSession) -> dict[str, Any]:
    reqs = session.requirements
    by_id = {r.id: r for r in reqs}
    confirmed = [r for r in reqs if usable(r)]
    area_list = load_areas()
    areas = {a.key: a.label for a in area_list}
    area_info = {a.key: a for a in area_list}

    fields = {}
    for key in SUMMARY_AREAS:
        label = areas.get(key, key)
        texts = [_summary_value(r, label) for r in confirmed if r.decision_area == key]
        unique = list(dict.fromkeys(texts))  # items settled by one answer read the same
        disputed = any(
            Flag.CONFLICT in r.flags and r.review_state is not ReviewState.REJECTED
            for r in reqs
            if r.decision_area == key
        )
        if unique:
            fields[label] = "; ".join(unique)
        else:
            fields[label] = "Needs a decision (see conflicts)" if disputed else TBC

    answered = [q for q in session.questions if q.state is QuestionState.ANSWERED and q.answer]
    remaining = [
        q
        for q in rank(session.questions)
        if q.state in (QuestionState.OPEN, QuestionState.DEFERRED)
    ]
    live_q = {
        q.id
        for q in session.questions
        if q.state in (QuestionState.OPEN, QuestionState.DEFERRED, QuestionState.ANSWERED)
    }
    # Open items that no live question asks about any more (e.g. its question was removed):
    # still listed, so "no remaining questions" can never hide an open point.
    unasked = [
        r
        for r in reqs
        if r.status in (Status.UNCLEAR, Status.MISSING)
        and r.review_state is not ReviewState.REJECTED
        and not any(i in live_q for i in r.linked_questions)
    ]
    included, excluded, to_confirm, type_labels, used_by_parts = _type_parts(session)
    checklist = [
        _summary_value(r, areas.get(r.decision_area, ""))
        for r in confirmed
        if (
            r.category in (Category.DELIVERABLE, Category.FEATURE)
            or r.decision_area == "deliverables"
        )
        and r.review_state is ReviewState.APPROVED
        and not _part_repeats(r, session.questions, used_by_parts)
    ] + included
    deliverables = areas.get("deliverables", "Deliverables")
    if included:
        n = len(included)
        current = fields.get(deliverables, TBC)
        more = " more" if current != TBC else ""  # "more" only when the row already says something
        agreed = f"{n}{more} part{'s' if n != 1 else ''} agreed with the client"
        fields[deliverables] = (
            f"{current}; {agreed} (see Deliverables checklist)"
            if current != TBC
            else f"{agreed} (see Deliverables checklist)"
        )
    done_items = [
        _summary_value(r, areas["definition_of_done"])
        for r in confirmed
        if r.decision_area == "definition_of_done"
    ]
    lock = session.lock or build_lock(reqs, session.scenarios)

    waiting: dict[str, list[str]] = {}
    for e in lock.must_not_decide_without_approval:
        r = by_id.get(e.item_id)
        waiting.setdefault(lock_bucket(r) if r else "Open", []).append(e.item_id)

    return {
        "session_id": session.session_id,
        "used_saved_responses": session.used_saved_responses,
        "notices": session.notices,
        "fields": fields,
        "conflicts": [
            {"id": c.id, "description": c.description} for c in session.conflicts if not c.resolved
        ],
        "requirements": [
            {
                "id": r.id,
                "text": r.text,
                "evidence": evidence_of(r),
                "stage": stage_of(r),
                "sign_off": sign_off_of(r),
                "detail": r.open_detail or "",
            }
            for r in reqs
        ],
        # kept for JSON consumers
        "confirmed": [
            {"id": r.id, "text": r.text, "evidence": evidence_of(r), "review": r.review_state.value}
            for r in confirmed
        ],
        # every answer, for JSON consumers
        "decisions": [
            {"id": q.id, "question": q.text, "answer": answer_label(q.answer)} for q in answered
        ],
        # answers the Requirements table and the checklist don't already show (no repeats)
        "other_decisions": [
            {
                "id": q.id,
                "question": brief_question_text(q.text),
                "answer": answer_label(q.answer),
            }
            for q in answered
            if not _shown_elsewhere(q, reqs, used_by_parts)
        ],
        "answered_count": len(answered),
        "typo_hints": possible_typos(session),
        "rules": [
            {"title": s.title, "rule": r.rule, "id": s.id}
            for s in session.scenarios
            for r in s.responses
            if r.id == s.chosen_response_id
        ],
        "readings": [
            {"id": i.requirement_id, "label": o.label, "description": o.description}
            for i in session.interpretations
            for o in i.options
            if o.id == i.chosen_option_id
        ],
        "project_types": type_labels,
        "checklist": checklist,
        "not_included": excluded,
        "to_confirm": to_confirm,
        "acceptance_criteria": done_items,
        # Suggested answers are listed as AI suggestions, never as decisions (rules 4 and 5).
        "remaining_questions": [
            {
                "id": q.id,
                "text": brief_question_text(q.text),
                "explanation": q.explanation,
                "suggested_answer": q.suggested_answer,
            }
            for q in remaining
        ],
        "unasked": [
            {"id": r.id, "status": r.status.value, "question": _open_question_for(r, area_info)}
            for r in unasked
        ],
        "lock": lock.model_dump(mode="json"),
        "waiting": waiting,
        "tbc": TBC,
    }


def render_brief(session: ProjectSession) -> Brief:
    data = brief_data(session)
    markdown = _env.get_template("brief.md.j2").render(original=session.original_text, **data)
    return Brief(markdown=markdown, data=data)
