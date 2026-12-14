"""Phase 1: the hand-authored knowledge files have the shapes the engines will rely on."""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

KNOWLEDGE = Path(__file__).resolve().parents[2] / "backend" / "shared" / "knowledge"
CONDITION = re.compile(r"^\s*(\w+)\s*==\s*(\w+)\s*$")

EXPECTED_AREAS = {
    "goal",
    "deliverables",
    "scope",
    "users_and_stakeholders",
    "functions_and_content",
    "inputs_and_dependencies",
    "constraints",
    "quality_needs",
    "timeline",
    "budget_and_resources",
    "responsibilities",
    "process_revisions_and_approvals",
    "definition_of_done",
}


def load(name: str) -> dict[str, Any]:
    data = yaml.safe_load((KNOWLEDGE / name).read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{name} must be a mapping"
    return data


def test_decision_areas_cover_all_thirteen() -> None:
    areas = load("decision_areas.yaml")
    assert set(areas) == EXPECTED_AREAS
    for key, area in areas.items():
        assert area["label"] and area["description"] and area["missing_text"], key
        assert area["relevance"] in {"always", "triggered"}, key
        if area["relevance"] == "triggered":
            assert area["triggers"], f"{key} is triggered but has no triggers"


def test_vague_terms_groups() -> None:
    groups = load("vague_terms.yaml")
    seen: set[str] = set()
    for name, group in groups.items():
        assert group["reason"] and group["question_hint"], name
        terms = group["terms"]
        assert terms and all(isinstance(t, str) and t == t.lower() for t in terms), name
        dupes = seen & set(terms)
        assert not dupes, f"terms listed twice: {dupes}"
        seen |= set(terms)
    for required in ["modern", "simple", "asap", "soon", "maybe", "flexible", "mostly", "quickly"]:
        assert required in seen, required


def test_dependency_map_shape() -> None:
    nodes = load("dependency_map.yaml")
    for key, node in nodes.items():
        assert node["label"], key
        assert node["affects"] and all(isinstance(a, str) for a in node["affects"]), key
        if "condition" in node:
            assert CONDITION.match(node["condition"]), f"{key}: bad condition {node['condition']!r}"


def test_dependency_map_has_payment_example() -> None:
    node = load("dependency_map.yaml")["online_payment"]
    assert CONDITION.match(node["condition"]).groups() == ("payment_model", "online")  # type: ignore[union-attr]
    assert {"gateway_selection", "digital_refund_policy"} <= set(node["affects"])


@pytest.mark.parametrize("key", list(load("scenario_bank.yaml")))
def test_scenario_bank_entries(key: str) -> None:
    sc = load("scenario_bank.yaml")[key]
    assert sc["title"] and sc["situation"] and sc["triggers"]
    assert sc["decision_area"] in EXPECTED_AREAS
    assert 2 <= len(sc["responses"]) <= 4
    ids = [r["id"] for r in sc["responses"]]
    assert len(set(ids)) == len(ids)
    for r in sc["responses"]:
        assert r["label"] and r["rule"]


def test_last_cake_scenario_exists() -> None:
    assert "last_item_two_customers" in load("scenario_bank.yaml")
