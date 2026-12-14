"""E08: lightweight dependency engine. A plain adjacency list from dependency_map.yaml, no NetworkX.

One level of traversal is enough for the MVP. Nothing here deletes anything: callers use the
results to hide questions (with a reason) or flag items for review.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from backend.shared.paths import KNOWLEDGE_DIR

MAP_PATH = KNOWLEDGE_DIR / "dependency_map.yaml"
_CONDITION = re.compile(r"^\s*(\w+)\s*==\s*(\w+)\s*$")


@dataclass(frozen=True)
class DepNode:
    key: str
    label: str
    condition: tuple[str, str] | None  # (decision_key, value)
    affects: tuple[str, ...]
    question: str | None = None  # plain question that settles the condition's decision
    signals: tuple[str, ...] = ()  # wording that says the condition holds (contradictions)
    why: str | None = None  # plain words: why the question matters (shown under it)
    suggested: str | None = None  # beginner default: this node's condition value (suggestion only)
    note: str | None = None  # one line on what choosing this node's value gives and costs


def normalise_value(value: object) -> str:
    """'Pay in person' -> 'pay_in_person'. Used to compare answers with condition values."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def parse_map(raw: dict[str, Any]) -> tuple[DepNode, ...]:
    nodes = []
    for key, body in raw.items():
        condition = None
        if body.get("condition"):
            match = _CONDITION.match(body["condition"])
            if not match:
                raise ValueError(f"{key}: bad condition {body['condition']!r}")
            condition = (match.group(1), match.group(2))
        nodes.append(
            DepNode(
                key,
                body.get("label", key),
                condition,
                tuple(body["affects"]),
                body.get("question"),
                tuple(str(x).lower() for x in body.get("signals", [])),
                body.get("why"),
                body.get("suggested"),
                body.get("note"),
            )
        )
    return tuple(nodes)


@lru_cache(maxsize=1)
def load_map(path: Path = MAP_PATH) -> tuple[DepNode, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return parse_map(raw)


def _nodes(nodes: tuple[DepNode, ...] | None) -> tuple[DepNode, ...]:
    return load_map() if nodes is None else nodes


def known_decisions(nodes: tuple[DepNode, ...] | None = None) -> dict[str, str]:
    """Every decision key the map knows about -> a label, for prompts and validation."""
    out: dict[str, str] = {}
    for n in _nodes(nodes):
        if n.condition:
            out.setdefault(n.condition[0], n.condition[0].replace("_", " "))
        else:
            out[n.key] = n.label
        for a in n.affects:
            out.setdefault(a, a.replace("_", " "))
    return out


def decision_values(decision: str, nodes: tuple[DepNode, ...] | None = None) -> list[str]:
    """Values a decision can take according to the map's conditions (e.g. payment_model)."""
    values: list[str] = []
    for n in _nodes(nodes):
        if n.condition and n.condition[0] == decision and n.condition[1] not in values:
            values.append(n.condition[1])
    return values


def decision_question(decision: str, nodes: tuple[DepNode, ...] | None = None) -> str | None:
    """The plain question that settles `decision`, if the map provides one."""
    for n in _nodes(nodes):
        if n.condition and n.condition[0] == decision and n.question:
            return n.question
    return None


def decision_why(decision: str, nodes: tuple[DepNode, ...] | None = None) -> str | None:
    """Why the question that settles `decision` matters, if the map says."""
    for n in _nodes(nodes):
        if n.condition and n.condition[0] == decision and n.why:
            return n.why
    return None


def decision_note(
    decision: str, value: str, nodes: tuple[DepNode, ...] | None = None
) -> str | None:
    """What choosing `value` for `decision` gives and costs, in one line, if the map says."""
    for n in _nodes(nodes):
        if n.condition == (decision, value) and n.note:
            return n.note
    return None


def decision_suggestion(decision: str, nodes: tuple[DepNode, ...] | None = None) -> str | None:
    """The beginner-friendly default value for `decision`, if the map gives one."""
    for n in _nodes(nodes):
        if n.condition and n.condition[0] == decision and n.suggested:
            return n.suggested
    return None


def dependents(decision: str, nodes: tuple[DepNode, ...] | None = None) -> list[str]:
    out: list[str] = []
    for n in _nodes(nodes):
        if n.key == decision or (n.condition and n.condition[0] == decision):
            out.extend(a for a in n.affects if a not in out)
    return out


def prerequisites(decision: str, nodes: tuple[DepNode, ...] | None = None) -> list[str]:
    out: list[str] = []
    for n in _nodes(nodes):
        if decision in n.affects:
            parent = n.condition[0] if n.condition else n.key
            if parent not in out:
                out.append(parent)
    return out


YES = frozenset({"yes", "true", "y"})
NO = frozenset({"no", "false", "n", "none"})
NO_VALUE = "__no__"  # a yes/no decision answered "no"


def is_yes_no(decision: str, nodes: tuple[DepNode, ...] | None = None) -> bool:
    """A decision with a single condition value (e.g. booking == yes, ordering == online) is
    asked as yes/no: yes means that value, no means none of its dependents apply."""
    return len(decision_values(decision, nodes)) == 1


def resolve_value(
    decision: str, value: object, nodes: tuple[DepNode, ...] | None = None
) -> str | None:
    """Map an answer onto the map's values: a known value, NO_VALUE for a yes/no decision answered
    "no", or None when the answer is unknown/custom (unknown stays unknown)."""
    chosen = normalise_value(value)
    values = decision_values(decision, nodes)
    if chosen in values:
        return chosen
    if len(values) == 1:
        if chosen in YES:
            return values[0]
        if chosen in NO:
            return NO_VALUE
    return None


def irrelevant_after(
    decision: str, value: object, nodes: tuple[DepNode, ...] | None = None
) -> set[str]:
    """Decisions that stop mattering once `decision` takes `value` (e.g. pay in person ->
    gateway_selection; booking = no -> booking rules). Anything also needed by the chosen value
    stays relevant."""
    chosen = resolve_value(decision, value, nodes)
    conditioned = [n for n in _nodes(nodes) if n.condition and n.condition[0] == decision]
    if chosen is None:
        return set()  # unknown or custom value: unknown stays unknown, hide nothing
    dropped = {
        a for n in conditioned if n.condition and n.condition[1] != chosen for a in n.affects
    }
    kept = {a for n in conditioned if n.condition and n.condition[1] == chosen for a in n.affects}
    return dropped - kept


def impact_flags(changed_decision: str, nodes: tuple[DepNode, ...] | None = None) -> list[str]:
    """Decisions to flag for review after `changed_decision` changes. Flags only, never deletes."""
    return dependents(changed_decision, nodes)


# --- contradictions (Improvement 3) -----------------------------------------------------------

NEGATIONS = frozenset({"no", "not", "without", "don't", "dont", "never", "won't", "wont", "nor"})
NEGATION_WINDOW = 3  # words before the phrase


@dataclass(frozen=True)
class SignalHit:
    """`text` says (or, if negated, denies) that `decision == value`."""

    decision: str
    value: str
    phrase: str
    negated: bool


def signal_hits(text: str, nodes: tuple[DepNode, ...] | None = None) -> list[SignalHit]:
    lowered = text.lower()
    hits: list[SignalHit] = []
    for n in _nodes(nodes):
        if not n.condition:
            continue
        for phrase in n.signals:
            for m in re.finditer(rf"(?<![\w-]){re.escape(phrase)}(?![\w-])", lowered):
                before = re.findall(r"[\w']+", lowered[: m.start()])[-NEGATION_WINDOW:]
                negated = any(w in NEGATIONS for w in before)
                hits.append(SignalHit(n.condition[0], n.condition[1], phrase, negated))
    return hits


def hits_conflict(a: SignalHit, b: SignalHit) -> bool:
    """Two statements about one decision that cannot both hold."""
    if a.decision != b.decision:
        return False
    if a.value == b.value:
        return a.negated != b.negated
    return not a.negated and not b.negated


def answer_conflicts(decision: str, answer: object, hit: SignalHit) -> bool:
    """Does a recorded answer to `decision` contradict an item's wording?"""
    if hit.decision != decision:
        return False
    chosen = resolve_value(decision, answer)
    if chosen is None:
        return False  # unknown or custom answer: we can't tell, so we don't guess
    if chosen == NO_VALUE:
        return not hit.negated
    return (hit.value == chosen) == hit.negated


# --- opposite wording (knowledge/opposite_terms.yaml) ---------------------------------------

OPPOSITES_PATH = MAP_PATH.parent / "opposite_terms.yaml"


@dataclass(frozen=True)
class OppositePair:
    name: str
    a: tuple[str, ...]
    b: tuple[str, ...]


@lru_cache(maxsize=1)
def load_opposites(path: Path = OPPOSITES_PATH) -> tuple[OppositePair, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return tuple(
        OppositePair(
            str(p["name"]),
            tuple(str(t).lower() for t in p["a"]),
            tuple(str(t).lower() for t in p["b"]),
        )
        for p in raw.get("pairs", [])
    )


def one_typo(a: str, b: str) -> bool:
    """True if a and b differ by exactly one inserted, deleted or changed letter."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1 :] == b[i + 1 :]
    return a[i:] == b[i + 1 :]


def _plain_terms(text: str, terms: tuple[str, ...]) -> list[str]:
    """Terms found in `text` as whole words or phrases, skipping negated ones ("not modern").
    A one-letter typo in a longer single word still counts ("classsic" -> classic): answers are
    typed in a hurry, and a missed contradiction costs more than a false alarm."""
    lowered = text.lower()
    words = [(m.group(0), m.start()) for m in re.finditer(r"[\w'-]+", lowered)]
    found = []
    for term in terms:
        starts = [m.start() for m in re.finditer(rf"(?<![\w-]){re.escape(term)}(?![\w-])", lowered)]
        if not starts and " " not in term and len(term) >= 6:
            starts = [pos for word, pos in words if len(word) >= 6 and one_typo(word, term)]
        for start in starts:
            before = re.findall(r"[\w']+", lowered[:start])[-NEGATION_WINDOW:]
            if not any(w in NEGATIONS for w in before):
                found.append(term)
                break
    return found


def opposite_terms(
    request_text: str, answer_text: str, pairs: tuple[OppositePair, ...] | None = None
) -> tuple[str, str] | None:
    """(request word, answer word) when the answer uses the opposite of the request's wording,
    e.g. ("modern", "classic"). None when they agree, or when the answer repeats the request's
    word as well (then it is a clarification, not a contradiction)."""
    for pair in load_opposites() if pairs is None else pairs:
        for mine, other in ((pair.a, pair.b), (pair.b, pair.a)):
            said = _plain_terms(request_text, mine)
            answered = _plain_terms(answer_text, other)
            if said and answered and not _plain_terms(answer_text, mine):
                return said[0], answered[0]
    return None
