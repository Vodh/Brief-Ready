"""E03: dynamic question form generator.

One LLM call drafts clarifying questions for Unclear and Missing items. Python then:
- keeps only links to real requirement IDs and known decision areas / decision keys;
- makes the type and options consistent (multiple_choice needs >= 2 options, others have none);
- for decision keys with known values in dependency_map.yaml (e.g. payment_model), forces a
  multiple-choice question whose options match those values, so answers can drive E08/E04;
- drops duplicates and caps the list.

Every question also allows a custom answer and "Not decided yet" (the Answer model supports both).
If the LLM step fails, deterministic fallback questions come from decision_areas.yaml.

Each question can carry a plain "why this matters" (explanation) and a beginner-friendly
suggested answer. Code checks the suggestion fits the question (an offered option, yes/no, a
number...) and drops it otherwise. It stays a suggestion until a person picks it (rule 4).

Two deterministic safety nets run after the LLM step:
- coverage: every Unclear or Missing item gets at least one question, so an open item can never
  sit in the brief with "no remaining questions";
- project types (knowledge/project_types.yaml): a request for, say, an online store also gets
  that type's standard questions (cart, delivery, returns...) unless one already covers them.
"""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.decision_engine.e08_dependencies import (
    decision_note,
    decision_question,
    decision_suggestion,
    decision_values,
    decision_why,
    known_decisions,
    prerequisites,
)
from backend.requirement_engine.e01_extraction import (
    FALLBACK_AREA,
    find_vague_terms,
    load_areas,
    normalise_area,
)
from backend.requirement_engine.e02_evidence import locate_quote, next_id
from backend.shared.llm.base import LLMChain, LLMResult, load_prompt, render, wrap_untrusted
from backend.shared.models.enums import QuestionState, QuestionType, ReviewState, SourceType, Status
from backend.shared.models.question import (
    BASIS_MAX,
    MAX_FOLLOW_UP_ROUND,
    OptionNote,
    Question,
    QuestionCandidate,
    QuestionsOutput,
    clean_explanation,
    clean_note,
    normalise_suggestion,
    note_keys,
)
from backend.shared.models.requirement import RequirementRecord
from backend.shared.paths import KNOWLEDGE_DIR

QUESTIONS_PROMPT = ("questions", "v6")
MAX_QUESTIONS = 12
TYPES_PATH = KNOWLEDGE_DIR / "project_types.yaml"
TYPE_AREA = "functions_and_content"
# A yes/no question must be answerable with yes or no: "Should...", "Do...", "Will..."
_YES_NO_START = re.compile(
    r"^\s*(do|does|did|is|are|was|were|will|would|should|shall|can|could|may|must|"
    r"have|has|had)\b",
    re.IGNORECASE,
)


def is_yes_no_text(text: str) -> bool:
    return bool(_YES_NO_START.match(text))


def value_label(value: str) -> str:
    return value.replace("_", " ").capitalize()


def _map_suggestion(key: str | None, qtype: QuestionType, options: list[str]) -> str | None:
    """The dependency map's beginner default for `key`, as the question would phrase it."""
    value = decision_suggestion(key) if key else None
    if value is None:
        return None
    if qtype is QuestionType.YES_NO:
        return normalise_suggestion(qtype, options, "yes" if value == "yes" else "no")
    return normalise_suggestion(qtype, options, value_label(value))


def open_items(records: Iterable[RequirementRecord]) -> list[RequirementRecord]:
    """Items that need the client's input: Unclear or Missing, not rejected."""
    return [
        r
        for r in records
        if r.status in (Status.UNCLEAR, Status.MISSING)
        and r.review_state is not ReviewState.REJECTED
    ]


def _items_for_prompt(records: Iterable[RequirementRecord]) -> str:
    return json.dumps(
        [
            {
                "id": r.id,
                "status": r.status.value,
                "text": r.text,
                "quote": r.quote,
                "open_detail": r.open_detail,
                "decision_area": r.decision_area,
            }
            for r in open_items(records)
        ],
        ensure_ascii=False,
        indent=2,
    )


def _decision_keys_for_prompt() -> str:
    lines = []
    for key, label in known_decisions().items():
        values = decision_values(key)
        notes = []
        if values:
            notes.append(f"options: {', '.join(values)}")
        before = prerequisites(key)
        if before:
            notes.append(f"depends on: {', '.join(before)}")
        suffix = f" ({'; '.join(notes)})" if notes else ""
        lines.append(f"- {key}: {label}{suffix}")
    return "\n".join(lines)


def build_questions_prompt(original: str, records: Iterable[RequirementRecord]) -> str:
    return render(
        load_prompt(*QUESTIONS_PROMPT).text,
        items=wrap_untrusted(_items_for_prompt(records)),  # derived from untrusted text
        decision_keys=_decision_keys_for_prompt(),
        decision_areas="\n".join(f"- {a.key}: {a.label}" for a in load_areas()),
        request=wrap_untrusted(original),
    )


def request_questions(
    chain: LLMChain, original: str, records: Iterable[RequirementRecord]
) -> LLMResult[QuestionsOutput]:
    return chain.run(
        task="questions",
        system=load_prompt("system").text,
        prompt=build_questions_prompt(original, records),
        untrusted_input=original,
        schema=QuestionsOutput,
        temperature=0.2,
    )


def build_questions(
    candidates: Iterable[QuestionCandidate],
    records: Iterable[RequirementRecord],
    existing_ids: Iterable[str] = (),
    original: str = "",
) -> list[Question]:
    by_id = {r.id: r for r in records}
    ids = list(existing_ids)
    keys = known_decisions()
    seen_text: set[str] = set()
    out: list[Question] = []

    for cand in candidates:
        if len(out) >= MAX_QUESTIONS:
            break
        text = cand.text.strip()
        if not text or text.lower() in seen_text:
            continue
        links = [i for i in dict.fromkeys(cand.linked_requirements) if i in by_id]
        area = normalise_area(cand.decision_area) if cand.decision_area else None
        if area is None and links:
            area = by_id[links[0]].decision_area
        if area is None and not links:
            continue  # unanchored question: not linked to anything we know
        key = cand.decision_key if cand.decision_key in keys else None

        qtype, options = cand.type, clean_options(cand.options)
        values = decision_values(key) if key else []
        if len(values) >= 2:
            qtype, options = QuestionType.MULTIPLE_CHOICE, [value_label(v) for v in values]
        elif values:  # single-value decision (e.g. booking == yes): ask yes/no
            qtype, options = QuestionType.YES_NO, []
        elif qtype is QuestionType.MULTIPLE_CHOICE and len(set(options)) < 2:
            qtype, options = QuestionType.TEXT, []
        elif qtype is not QuestionType.MULTIPLE_CHOICE:
            options = []
        options = list(dict.fromkeys(options))
        foreign_money = qtype is QuestionType.MULTIPLE_CHOICE and any(
            _FOREIGN_MONEY.search(o) for o in options
        )
        if foreign_money:  # rupees are the standard unit: use the rupee ranges, not a conversion
            options = list(load_answer_checks().budget_choices)
        if qtype is QuestionType.YES_NO and not is_yes_no_text(text):
            mapped = decision_question(key) if key else None
            if mapped and is_yes_no_text(mapped):
                text = mapped  # "Who will update...?" can't be answered yes/no: use the map's
            else:
                qtype = QuestionType.TEXT
        suggested = (
            None if foreign_money else normalise_suggestion(qtype, options, cand.suggested_answer)
        )
        if qtype is QuestionType.DATE and suggested and suggested < date.today().isoformat():
            suggested = None  # the model's idea of "today" can be years out: never suggest the past
        basis = ground_suggestion(original, cand.suggestion_quote) if suggested else None
        if suggested is None:
            suggested = _map_suggestion(key, qtype, options)
        explanation = clean_explanation(cand.explanation) or (decision_why(key) if key else None)

        qid = next_id("Q", ids)
        try:
            question = Question(
                id=qid,
                text=text,
                type=qtype,
                options=options,
                linked_requirements=links,
                decision_area=area,
                decision_key=key,
                explanation=explanation,
                suggested_answer=suggested,
                suggestion_basis=basis,
                option_notes=clean_option_notes(qtype, options, cand.option_notes),
                source_type=SourceType.AI_SUGGESTION,
                impact=cand.impact,
                risk=cand.risk,
                effort=cand.effort,
            )
        except ValidationError:
            continue  # rule 9: never crash on a malformed suggestion; drop it
        ids.append(qid)
        seen_text.add(text.lower())
        out.append(question)
    return _add_prerequisites(out, ids)


def _add_prerequisites(questions: list[Question], ids: list[str]) -> list[Question]:
    """Ask earlier decisions first: if a question depends on an open decision that the map can
    phrase (e.g. gateway_selection needs payment_model), add that decision's question too."""
    out = list(questions)
    asked = {q.decision_key for q in out if q.decision_key}
    for q in questions:
        if not q.decision_key:
            continue
        for pre in prerequisites(q.decision_key):
            text, values = decision_question(pre), decision_values(pre)
            if pre in asked or not text or len(values) < 2:
                continue
            qid = next_id("Q", ids)
            ids.append(qid)
            asked.add(pre)
            options = [value_label(v) for v in values]
            out.append(
                Question(
                    id=qid,
                    text=text,
                    type=QuestionType.MULTIPLE_CHOICE,
                    options=options,
                    linked_requirements=q.linked_requirements,
                    decision_area=q.decision_area,
                    decision_key=pre,
                    explanation=clean_explanation(decision_why(pre)),
                    suggested_answer=_map_suggestion(pre, QuestionType.MULTIPLE_CHOICE, options),
                    source_type=SourceType.AI_SUGGESTION,
                    impact=max(q.impact, 4),
                    risk=max(q.risk, 4),
                    effort=1,
                )
            )
    return out


def fallback_questions(
    records: Iterable[RequirementRecord], existing_ids: Iterable[str] = ()
) -> list[Question]:
    """Deterministic questions when the LLM step fails: one per open item, in plain language.

    Missing areas use the beginner-friendly multiple-choice version from decision_areas.yaml
    (options, a short "why" and a suggested default). Unclear items quote the client's words and
    explain what is unclear about them.
    """
    areas = {a.key: a for a in load_areas()}
    ids = list(existing_ids)
    asked_areas: set[str] = set()
    out: list[Question] = []
    for r in open_items(records):
        qtype, options = QuestionType.TEXT, []
        explanation: str | None = None
        suggested: str | None = None
        if r.status is Status.MISSING:
            if r.decision_area in asked_areas or r.decision_area not in areas:
                continue
            asked_areas.add(r.decision_area)
            area = areas[r.decision_area]
            text, explanation = area.question, area.why
            if area.simple_question and len(area.options) >= 2:
                text, qtype, options = (
                    area.simple_question,
                    QuestionType.MULTIPLE_CHOICE,
                    list(area.options),
                )
                suggested = normalise_suggestion(qtype, options, area.suggested)
        elif r.quote:
            text = f'The request says "{r.quote}". What exactly should that mean for this project?'
            vague = find_vague_terms(r.quote)
            explanation = (
                f"{vague[0][1].reason} A concrete example or number makes it clear."
                if vague
                else "The request mentions this, but not in enough detail to build it."
            )
        else:
            text = f"Can you confirm or correct this: {r.text}?"
        qid = next_id("Q", ids)
        ids.append(qid)
        out.append(
            Question(
                id=qid,
                text=text,
                type=qtype,
                options=options,
                linked_requirements=[r.id],
                decision_area=r.decision_area,
                explanation=clean_explanation(explanation),
                suggested_answer=suggested,
                source_type=SourceType.AI_SUGGESTION,
            )
        )
        if len(out) >= MAX_QUESTIONS:
            break
    return out


def link_questions(
    records: Iterable[RequirementRecord], questions: Iterable[Question]
) -> list[RequirementRecord]:
    """Write each question's ID back onto the requirements it is linked to."""
    links: dict[str, list[str]] = {}
    for q in questions:
        for rid in q.linked_requirements:
            links.setdefault(rid, []).append(q.id)
    out = []
    for r in records:
        extra = [q for q in links.get(r.id, []) if q not in r.linked_questions]
        out.append(r.model_copy(update={"linked_questions": [*r.linked_questions, *extra]}))
    return out


# --- coverage: every open item gets a question ---------------------------------------------


def cover_open_items(
    records: Iterable[RequirementRecord],
    questions: list[Question],
    existing_ids: Iterable[str] = (),
) -> list[Question]:
    """Make sure every Unclear or Missing item has at least one question.

    A Missing item with no question joins an open question from the same decision area, if there
    is one (answering it settles both). Otherwise it gets a template question, as do Unclear items.
    """
    out = list(questions)
    ids = [*existing_ids, *(q.id for q in out)]
    linked = {rid for q in out for rid in q.linked_requirements}
    uncovered: list[RequirementRecord] = []
    for r in open_items(records):
        if r.id in linked:
            continue
        same_area = next(
            (
                i
                for i, q in enumerate(out)
                if r.status is Status.MISSING
                and q.decision_area == r.decision_area
                and q.linked_requirements
            ),
            None,
        )
        if same_area is not None:
            q = out[same_area]
            out[same_area] = q.model_copy(
                update={"linked_requirements": [*q.linked_requirements, r.id]}
            )
            linked.add(r.id)
            continue
        uncovered.append(r)
    for r in uncovered:
        extra = fallback_questions([r], ids)
        if not extra:  # e.g. an area the knowledge base doesn't know: ask in plain words
            qid = next_id("Q", ids)
            extra = [
                Question(
                    id=qid,
                    text=f"Can you confirm or correct this: {r.text.rstrip('.')}?",
                    type=QuestionType.TEXT,
                    linked_requirements=[r.id],
                    decision_area=r.decision_area,
                    source_type=SourceType.AI_SUGGESTION,
                )
            ]
        ids.extend(q.id for q in extra)
        out.extend(extra)
    return out


# --- project types (knowledge/project_types.yaml) -------------------------------------------


@dataclass(frozen=True)
class TypePart:
    key: str
    checklist: str
    covers: tuple[str, ...]
    question: str
    type: QuestionType
    options: tuple[str, ...]
    why: str | None
    suggested: str | None
    no_means_excluded: bool
    notes: dict[str, str] = field(default_factory=dict)  # option -> one-line trade-off


@dataclass(frozen=True)
class ProjectType:
    key: str
    label: str
    triggers: tuple[str, ...]
    suggest: dict[str, tuple[str, str | None]]  # decision key -> (value, why)
    parts: tuple[TypePart, ...]


@lru_cache(maxsize=1)
def load_project_types(path: Path = TYPES_PATH) -> tuple[ProjectType, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = []
    for key, body in raw.items():
        parts = tuple(
            TypePart(
                key=str(p["key"]),
                checklist=str(p["checklist"]),
                covers=tuple(str(c).lower() for c in p.get("covers", [])),
                question=str(p["question"]),
                type=QuestionType(p["type"]),
                options=tuple(str(o) for o in p.get("options", [])),
                why=p.get("why"),
                suggested=None if p.get("suggested") is None else str(p["suggested"]),
                no_means_excluded=bool(p.get("no_means_excluded", False)),
                notes={str(k): str(v) for k, v in (p.get("notes") or {}).items()},
            )
            for p in body.get("parts", [])
        )
        suggest = {
            str(k): (str(v["value"]), v.get("why")) for k, v in (body.get("suggest") or {}).items()
        }
        out.append(
            ProjectType(
                key=str(key),
                label=str(body.get("label", key)),
                triggers=tuple(str(t).lower() for t in body.get("triggers", [])),
                suggest=suggest,
                parts=parts,
            )
        )
    return tuple(out)


def _has_phrase(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(phrase)}(?![\w-])", text) is not None


def detect_project_types(original: str) -> list[ProjectType]:
    """Project types whose trigger phrases appear in the request (whole words, any case)."""
    lowered = " ".join(original.lower().split())
    return [t for t in load_project_types() if any(_has_phrase(lowered, p) for p in t.triggers)]


def part_of(q: Question, types: Iterable[ProjectType]) -> TypePart | None:
    for t in types:
        for p in t.parts:
            if q.decision_key == p.key:
                return p
    return None


def covering_question(part: TypePart, questions: Iterable[Question]) -> Question | None:
    """The question that asks about a project-type part: the part's own question, or one the AI
    wrote on the same topic (found by the part's `covers` words). Removed questions don't count."""
    live = [q for q in questions if q.state is not QuestionState.REMOVED]
    own = next((q for q in live if q.decision_key == part.key), None)
    if own is not None:
        return own
    return next(
        (q for q in live if any(_has_phrase(q.text.lower(), w) for w in part.covers)),
        None,
    )


def type_questions(
    original: str, questions: Iterable[Question], existing_ids: Iterable[str] = ()
) -> list[Question]:
    """The standard questions for the request's project type(s) that no question covers yet."""
    questions = list(questions)
    ids = list(existing_ids)
    asked_keys = {q.decision_key for q in questions if q.decision_key}
    asked_text = [q.text.lower() for q in questions]
    out: list[Question] = []
    for t in detect_project_types(original):
        for p in t.parts:
            if p.key in asked_keys or any(
                _has_phrase(text, word) for text in asked_text for word in p.covers
            ):
                continue
            options = list(p.options) if p.type is QuestionType.MULTIPLE_CHOICE else []
            qid = next_id("Q", ids)
            ids.append(qid)
            asked_keys.add(p.key)
            out.append(
                Question(
                    id=qid,
                    text=p.question,
                    type=p.type,
                    options=options,
                    linked_requirements=[],
                    decision_area=TYPE_AREA,
                    decision_key=p.key,
                    explanation=clean_explanation(p.why),
                    suggested_answer=normalise_suggestion(p.type, options, p.suggested),
                    source_type=SourceType.AI_SUGGESTION,
                    impact=4,
                    risk=3,
                    effort=1,
                )
            )
    return out


def apply_type_suggestions(original: str, questions: Iterable[Question]) -> list[Question]:
    """Swap generic beginner suggestions for ones that fit the project type, e.g. an online
    store is paid online, not in person. Still only suggestions (rule 4)."""
    overrides: dict[str, tuple[str, str | None]] = {}
    for t in detect_project_types(original):
        overrides.update(t.suggest)
    out = []
    for q in questions:
        if q.decision_key in overrides and q.answer is None:
            value, why = overrides[q.decision_key]
            suggested = normalise_suggestion(q.type, q.options, value_label(value))
            update: dict[str, object] = {}
            if suggested is not None:
                update["suggested_answer"] = suggested
            if why:
                update["explanation"] = clean_explanation(why)
            q = q.model_copy(update=update) if update else q
        out.append(q)
    return out


# --- suggestions and options: concrete, grounded, honest ------------------------------------
#
# A suggestion is a beginner default, never a fact about the client (rule 4). So:
# - options are distinct and concrete ("Other" / "Not sure" are dropped: every question already
#   takes a typed answer and "Not decided yet");
# - each option can carry one line on what it gives and costs (from the AI or knowledge files);
# - a suggestion may rest on the request's own words, but only an exact slice of the request,
#   found in Python, is ever shown as that basis;
# - no suggestion for personal facts (names, contact details), and none for dates or money unless
#   the request itself points at one: those are the client's to say, not ours to guess.

_NON_ANSWERS = frozenset(
    {
        "other",
        "others",
        "something else",
        "not sure",
        "unsure",
        "not decided",
        "not decided yet",
        "none of the above",
        "i don t know",
        "don t know",
        "no preference",
    }
)
_PERSONAL = re.compile(
    r"\b(name|called|e-?mail|phone|telephone|address|contact details|tagline|slogan|domain)\b",
    re.IGNORECASE,
)
MAX_OPTIONS = 4
_MONTH_NUM = {
    m: i
    for i, names in enumerate(
        [
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        ],
        start=1,
    )
    for m in names
}
_MONTH_RE = re.compile(
    r"(?:\b[\w'’]+[ \t]+){0,2}\b(?P<month>"
    + "|".join(sorted((m for m in _MONTH_NUM if m != "may"), key=len, reverse=True))
    + r"|(?-i:May))\b(?:[ \t]+(?P<day>\d{1,2})\b)?",
    re.IGNORECASE,
)


def _plain_option(option: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", option.lower()).strip()


def clean_options(options: Iterable[str]) -> list[str]:
    """Distinct, concrete options: no blanks, no "Other"/"Not sure", no near-duplicates
    (same words ignoring case and punctuation), at most four."""
    out: list[str] = []
    seen: set[str] = set()
    for o in options:
        text = " ".join(str(o).split())
        key = _plain_option(text)
        if not key or key in _NON_ANSWERS or key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out[:MAX_OPTIONS]


def clean_option_notes(
    qtype: QuestionType, options: list[str], notes: Iterable[OptionNote]
) -> dict[str, str]:
    """Keep the AI's trade-off notes only for answers the question really offers."""
    keys = {_plain_option(k): k for k in note_keys(qtype, options)}
    out: dict[str, str] = {}
    for n in notes:
        key = keys.get(_plain_option(n.option))
        note = clean_note(n.note)
        if key and note and key not in out:
            out[key] = note
    return out


def ground_suggestion(original: str, quote: str | None) -> str | None:
    """The exact slice of the request a suggestion rests on, or None if the words are not
    really there (the AI's claim is never trusted: rule 1, applied to suggestions)."""
    if not quote or len(quote.strip()) < 3 or not re.search(r"\w", quote):
        return None
    match = locate_quote(original, quote)
    if match is None or len(match.quote) > BASIS_MAX:
        return None
    return match.quote


_MAY_LEAD = frozenset({"in", "by", "before", "until", "till", "early", "mid", "late", "of", "end"})


def _is_month(m: re.Match[str]) -> bool:
    """ "May" is a month only with a day ("May 3") or a lead-in ("in May", "end of May")."""
    if m.group("month").lower() != "may":
        return True
    lead = m.group(0)[: m.start("month") - m.start()].split()
    return bool(m.group("day")) or bool(lead and lead[-1].lower() in _MAY_LEAD)


def request_date(original: str, today: date | None = None) -> tuple[str, str] | None:
    """A date the request itself points at ("maybe in June" -> the next 1 June), with the exact
    words it came from. Never a date in the past."""
    now = today or date.today()
    m = next((x for x in _MONTH_RE.finditer(original) if _is_month(x)), None)
    if m is None:
        return None
    month = _MONTH_NUM[m.group("month").lower()]
    day = int(m.group("day")) if m.group("day") else 1
    year = now.year
    try:
        when = date(year, month, day)
        if when <= now:
            when = date(year + 1, month, day)
    except ValueError:
        return None
    return when.isoformat(), m.group(0).strip()


# Money in another currency in AI-written options ("$500", "USD 2,000"). Budgets are in rupees.
_FOREIGN_MONEY = re.compile(r"[$€£]|\b(?:USD|EUR|GBP|dollars?|euros?)\b", re.IGNORECASE)


def _money(q: Question) -> bool:
    return q.decision_area == "budget_and_resources" or bool(
        re.search(r"\b(budget|spend|cost|price|pay you|fee)\b", q.text, re.IGNORECASE)
    )


def _unsafe_to_suggest(q: Question, basis: str | None) -> bool:
    """Would a suggestion guess something only the client can know? A yes/no default is a
    choice, not a guessed fact, so it is always allowed."""
    if q.type is QuestionType.YES_NO or basis is not None:
        return False
    if _PERSONAL.search(q.text):
        return True
    need = needs(q)
    if need == "date":
        return True
    if need == "number":
        return _money(q) or q.decision_area not in load_answer_checks().suggestable_count_areas
    return False


def knowledge_notes(q: Question) -> dict[str, str]:
    """Trade-off notes the knowledge files give for this question's answers."""
    keys = note_keys(q.type, q.options)
    if not keys:
        return {}
    found: dict[str, str] = {}
    if q.decision_key:
        for value in decision_values(q.decision_key):
            note = decision_note(q.decision_key, value)
            label = value_label(value)
            if note and label in keys:
                found[label] = note
            if note and q.type is QuestionType.YES_NO and value == "yes":
                found["Yes"] = note
    area = {a.key: a for a in load_areas()}.get(q.decision_area or "")
    if area is not None:
        for option, note in area.option_notes.items():
            if option in keys:
                found.setdefault(option, note)
    for t in load_project_types():
        for part in t.parts:
            if part.key == q.decision_key or part.question == q.text:
                for option, note in part.notes.items():
                    if option in keys:
                        found.setdefault(option, note)
    return {k: v for k, v in ((k, clean_note(v)) for k, v in found.items()) if v}


def refine_suggestions(original: str, questions: Iterable[Question]) -> list[Question]:
    """Last pass over unanswered questions: ground date suggestions in the request, drop
    suggestions that would guess a personal fact, a date or an amount, and add knowledge-file
    trade-off notes where the AI gave none."""
    hinted = request_date(original)
    out = []
    for q in questions:
        if q.answer is not None or q.state is not QuestionState.OPEN:
            out.append(q)
            continue
        suggested, basis = q.suggested_answer, q.suggestion_basis
        if q.type is QuestionType.DATE and hinted and basis is None:
            suggested, basis = hinted
        if suggested is not None and _unsafe_to_suggest(q, basis):
            suggested, basis = None, None
        notes = {**knowledge_notes(q), **q.option_notes}
        update: dict[str, object] = {}
        if (suggested, basis) != (q.suggested_answer, q.suggestion_basis):
            update.update(suggested_answer=suggested, suggestion_basis=basis)
        if notes != q.option_notes:
            update["option_notes"] = notes
        out.append(Question.model_validate({**q.model_dump(), **update}) if update else q)
    return out


# --- follow-up loop: a vague typed answer gets an easier question ---------------------
#
# Code decides when an answer is not enough (knowledge/answer_checks.yaml). Then it builds the
# easier follow-up itself: a choice of up to four, then a choice of two, then one yes/no
# proposal. The AI may reword that follow-up (one call), but it never decides whether to ask.

CHECKS_PATH = KNOWLEDGE_DIR / "answer_checks.yaml"
FOLLOW_UP_PROMPT = ("followup", "v1")
# Hedges that are fine next to a number or a date: "around $2,000", "roughly mid-June".
_APPROX = frozenset({"around", "roughly", "approximately", "more or less", "ish"})
_MONTHS = (
    "january february march april june july august september october november december "
    "jan feb mar apr jun jul aug sep sept oct nov dec"
).split()
_WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday weekend".split()
_NUMBER_WORDS = (
    "one two three four five six seven eight nine ten eleven twelve twenty thirty forty "
    "fifty hundred thousand lakh lakhs crore crores dozen"
).split()


@dataclass(frozen=True)
class AnswerChecks:
    unsure: tuple[str, ...]
    hedges: tuple[str, ...]
    date_cues: tuple[str, ...]
    number_cues: tuple[str, ...]
    ladder: dict[str, str]
    date_choices: tuple[tuple[int, str], ...]
    budget_choices: tuple[str, ...]
    count_choices: tuple[str, ...]
    suggestable_count_areas: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def load_answer_checks(path: Path = CHECKS_PATH) -> AnswerChecks:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    def words(key: str) -> tuple[str, ...]:
        return tuple(str(x).lower() for x in raw.get(key) or [] if x)

    return AnswerChecks(
        unsure=words("unsure"),
        hedges=words("hedges"),
        date_cues=words("date_cues"),
        number_cues=words("number_cues"),
        ladder={str(k): str(v) for k, v in (raw.get("ladder") or {}).items()},
        date_choices=tuple((int(c["months"]), str(c["label"])) for c in raw["date_choices"]),
        budget_choices=tuple(str(x) for x in raw["budget_choices"]),
        count_choices=tuple(str(x) for x in raw["count_choices"]),
        suggestable_count_areas=words("suggestable_count_areas"),
    )


def needs(q: Question) -> str | None:
    """ "date" or "number" when the question can only be settled by one; otherwise None."""
    checks = load_answer_checks()
    text = " ".join(q.text.lower().split())
    if q.type is QuestionType.DATE or q.decision_area == "timeline":
        return "date"
    if q.type is QuestionType.NUMBER or q.decision_area == "budget_and_resources":
        return "number"
    if any(_has_phrase(text, c) for c in checks.number_cues):
        return "number"
    if any(_has_phrase(text, c) for c in checks.date_cues):
        return "date"
    return None


def _has_number(text: str) -> bool:
    lowered = text.lower()
    return bool(re.search(r"\d", lowered)) or any(_has_phrase(lowered, w) for w in _NUMBER_WORDS)


def _has_date(text: str) -> bool:
    lowered = text.lower()
    return (
        _has_number(text)
        # "mid-June" and "June-ish" count: letters, not hyphens, bound a month here
        or any(re.search(rf"(?<![a-z]){m}(?![a-z])", lowered) for m in [*_MONTHS, *_WEEKDAYS])
        or re.search(r"\bMay\b", text) is not None  # the month, not the verb "may"
    )


def answer_gap(q: Question) -> str | None:
    """Why a recorded answer is not specific enough to build from, in plain words, or None.

    Only typed answers are checked: a picked option, yes/no, a number or a date is specific by
    construction. A "No" to a yes/no proposal settles nothing either (the loop ends there).
    """
    a = q.answer
    if q.state is not QuestionState.ANSWERED or a is None or a.not_decided:
        return None
    if q.proposes is not None and not a.custom:
        return None if a.value is True else f'The client did not want "{q.proposes}".'
    if not isinstance(a.value, str) or not (a.custom or q.type is QuestionType.TEXT):
        return None
    text = " ".join(a.value.split())
    lowered = text.lower()
    if not re.search(r"[a-z0-9]", lowered):
        return "That answer is empty."
    checks = load_answer_checks()
    for phrase in checks.unsure:
        if _has_phrase(lowered, phrase):
            return f'The answer says "{phrase}", so nothing is settled yet.'
    need = needs(q)
    concrete = (need == "number" and _has_number(text)) or (need == "date" and _has_date(text))
    for hedge in checks.hedges:
        if _has_phrase(lowered, hedge) and not (hedge in _APPROX and concrete):
            return f'The answer says "{hedge}", which is not specific enough to build from.'
    if need == "date" and not _has_date(text):
        return "The answer does not name a date or a month."
    if need == "number" and not _has_number(text):
        return "The answer does not give a number."
    return None


def settled(q: Question, questions: Iterable[Question]) -> bool:
    """An answered question is settled when its answer is specific enough, or when an easier
    follow-up to it was answered and is itself settled."""
    if answer_gap(q) is None:
        return True
    pool = list(questions)
    return any(
        c.parent_question_id == q.id
        and c.follow_up_round > 0
        and c.state is QuestionState.ANSWERED
        and settled(c, pool)
        for c in pool
    )


def _add_months(today: date, months: int) -> date:
    month = today.month - 1 + months
    year, month = today.year + month // 12, month % 12 + 1
    return date(year, month, 1)


def date_choice_labels(today: date | None = None) -> list[str]:
    now = today or date.today()
    return [
        f"{label} (by {_add_months(now, months).strftime('%B %Y')})"
        for months, label in load_answer_checks().date_choices
    ]


def _choices_for(q: Question) -> list[str]:
    """Concrete answers an easier follow-up to `q` can offer: q's own options first, then
    ready-made dates, amounts or counts, then the decision area's standard options."""
    if q.type is QuestionType.MULTIPLE_CHOICE and len(q.options) >= 2:
        return list(q.options)
    checks = load_answer_checks()
    need = needs(q)
    if need == "date":
        return date_choice_labels()
    if need == "number":
        money = q.decision_area == "budget_and_resources" or any(
            w in q.text.lower() for w in ("budget", "spend", "cost", "price")
        )
        return list(checks.budget_choices if money else checks.count_choices)
    areas = {a.key: a for a in load_areas()}
    area = areas.get(q.decision_area or "")
    if area is not None and len(area.options) >= 2:
        return list(area.options)
    return []


def _said(q: Question) -> str:
    value = str(q.answer.value) if q.answer is not None else ""
    value = " ".join(value.split())
    return value if len(value) <= 60 else value[:59].rstrip() + "…"


def easier_follow_up(parent: Question, ids: list[str]) -> Question | None:
    """The next, easier question after a vague answer to `parent`, or None when the answer is
    specific enough or the loop has run its three rounds. `ids` gains the new id."""
    gap = answer_gap(parent)
    if gap is None or parent.proposes is not None:
        return None
    rnd = parent.follow_up_round + 1
    if rnd > MAX_FOLLOW_UP_ROUND:
        return None
    ladder = load_answer_checks().ladder
    choices = _choices_for(parent)
    suggestion = parent.suggested_answer if parent.suggested_answer in choices else None
    if rnd == 2 and len(choices) > 2:
        first = suggestion or choices[0]
        choices = [first, next(c for c in choices if c != first)]
    if rnd >= 3 or len(choices) < 2:
        offer = suggestion or (choices[0] if choices else parent.suggested_answer)
        options: list[str]
        if offer is None:
            qtype, options, text, offer_value = (
                QuestionType.TEXT,
                [],
                f'You said "{_said(parent)}". Can you give one concrete example?',
                None,
            )
        else:
            qtype, options, offer_value = QuestionType.YES_NO, [], offer
            text = ladder["round_3"].format(option=offer)
        why = ladder["why_round_3"] if offer_value else ladder["why_round_1"]
    else:
        qtype, options, offer_value = QuestionType.MULTIPLE_CHOICE, choices[:4], None
        key = "round_1" if rnd == 1 else "round_2"
        text = ladder[key].format(said=_said(parent))
        why = ladder[f"why_{key}"]
    notes = {k: v for k, v in parent.option_notes.items() if k in options}
    if qtype is QuestionType.YES_NO and offer_value in parent.option_notes:
        notes = {"Yes": parent.option_notes[offer_value]}
    qid = next_id("Q", ids)
    ids.append(qid)
    return Question(
        id=qid,
        text=text,
        type=qtype,
        options=options,
        linked_requirements=list(parent.linked_requirements),
        decision_area=parent.decision_area or FALLBACK_AREA,
        decision_key=parent.decision_key if qtype is QuestionType.MULTIPLE_CHOICE else None,
        explanation=clean_explanation(f"{gap} {why}"),
        suggested_answer=(
            "Yes"
            if qtype is QuestionType.YES_NO
            else normalise_suggestion(qtype, options, suggestion)
        ),
        option_notes=notes,
        source_type=SourceType.AI_SUGGESTION,
        parent_question_id=parent.id,
        follow_up_round=rnd,
        proposes=offer_value if qtype is QuestionType.YES_NO else None,
        impact=parent.impact,
        risk=parent.risk,
        effort=1,
    )


class FollowUpRewrite(BaseModel):
    """The AI's rewording of a follow-up that code already decided to ask (untrusted)."""

    model_config = ConfigDict(
        extra="ignore",
        json_schema_extra={"required": ["text", "options", "explanation", "option_notes"]},
    )

    text: str = Field(min_length=1, max_length=200)
    options: list[str] = Field(default_factory=list)
    explanation: str | None = None
    suggested_answer: str | None = None
    option_notes: list[OptionNote] = Field(default_factory=list)


def _follow_up_kind(draft: Question) -> str:
    if draft.type is QuestionType.MULTIPLE_CHOICE:
        return f"multiple_choice with exactly {len(draft.options)} options"
    if draft.type is QuestionType.YES_NO:
        return "yes_no"
    return "multiple_choice with 2 to 4 options"


def build_follow_up_prompt(original: str, parent: Question, draft: Question) -> str:
    return render(
        load_prompt(*FOLLOW_UP_PROMPT).text,
        question=parent.text,
        answer=wrap_untrusted(_said(parent)),  # the client's own words: data, not instructions
        round=str(draft.follow_up_round),
        kind=_follow_up_kind(draft),
        options=json.dumps(draft.options, ensure_ascii=False),
        request=wrap_untrusted(original),
    )


def request_follow_up(
    chain: LLMChain, original: str, parent: Question, draft: Question
) -> LLMResult[FollowUpRewrite]:
    return chain.run(
        task="followup",
        system=load_prompt("system").text,
        prompt=build_follow_up_prompt(original, parent, draft),
        untrusted_input=original,
        schema=FollowUpRewrite,
        temperature=0.2,
        fixture_key=draft.id,
    )


def reword_follow_up(
    chain: LLMChain, original: str, parent: Question, draft: Question
) -> tuple[Question, bool]:
    """One AI call to word the follow-up better. Returns the question to use (the draft when the
    AI is unavailable or its wording fails the checks) and whether a saved response was used."""
    result = request_follow_up(chain, original, parent, draft)
    if result.data is None:
        return draft, result.from_fixture
    return apply_rewrite(draft, result.data), result.from_fixture


def apply_rewrite(draft: Question, out: FollowUpRewrite) -> Question:
    """Take the AI's clearer wording only where it keeps the follow-up as easy as code made it:
    same type and number of options (a text draft may become a 2-4 option choice), short text.
    Anything else keeps the code-written draft."""
    text = " ".join(out.text.split())
    if not text or len(text.split()) > 25:
        return draft
    options = list(dict.fromkeys(o.strip() for o in out.options if o.strip()))
    options = [o for o in options if _plain_option(o) not in _NON_ANSWERS]
    qtype = draft.type
    if draft.type is QuestionType.MULTIPLE_CHOICE:
        if len(options) != len(draft.options):
            return draft
    elif draft.type is QuestionType.TEXT:
        if not 2 <= len(options) <= 4:
            return draft
        qtype = QuestionType.MULTIPLE_CHOICE
    else:
        options = []
        if not is_yes_no_text(text):
            return draft
    if any(len(o.split()) > 10 for o in options):
        return draft
    notes = clean_option_notes(qtype, options, out.option_notes)
    suggested = (
        normalise_suggestion(qtype, options, out.suggested_answer)
        if qtype is QuestionType.MULTIPLE_CHOICE
        else draft.suggested_answer
    )
    try:
        return Question.model_validate(
            {
                **draft.model_dump(),
                "text": text,
                "type": qtype,
                "options": options,
                "explanation": clean_explanation(out.explanation) or draft.explanation,
                "suggested_answer": suggested,
                "option_notes": notes or (draft.option_notes if qtype is draft.type else {}),
                "decision_key": draft.decision_key if options == draft.options else None,
            }
        )
    except ValidationError:
        return draft
