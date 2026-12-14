"""frontend/src/types must mirror the backend enums and models."""

import re
from enum import StrEnum
from pathlib import Path

import pytest
from pydantic import BaseModel

from backend.shared.models import (
    decision,
    enums,
    interpretation,
    question,
    requirement,
    scenario,
    session,
)

TYPES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "types"

ENUMS: dict[str, type[StrEnum]] = {
    "STATUSES": enums.Status,
    "SOURCE_TYPES": enums.SourceType,
    "REVIEW_STATES": enums.ReviewState,
    "CATEGORIES": enums.Category,
    "QUESTION_TYPES": enums.QuestionType,
    "QUESTION_STATES": enums.QuestionState,
    "DECISION_ACTIONS": enums.DecisionAction,
    "LOCK_CATEGORIES": enums.LockCategory,
    "KNOWN_FLAGS": enums.Flag,
    "ACTORS": enums.Actor,
    "ORCHESTRATOR_STATES": enums.OrchestratorState,
}

MODELS: dict[str, type[BaseModel]] = {
    "ChangeEvent": requirement.ChangeEvent,
    "RequirementRecord": requirement.RequirementRecord,
    "Answer": question.Answer,
    "Question": question.Question,
    "Decision": decision.Decision,
    "Conflict": decision.Conflict,
    "InterpretationOption": interpretation.InterpretationOption,
    "Interpretation": interpretation.Interpretation,
    "ScenarioResponse": scenario.ScenarioResponse,
    "Scenario": scenario.Scenario,
    "LockEntry": session.LockEntry,
    "SemanticLock": session.SemanticLock,
    "ProjectSession": session.ProjectSession,
}


@pytest.mark.parametrize("ts_name", list(ENUMS))
def test_enum_values_match(ts_name: str) -> None:
    source = (TYPES / "enums.ts").read_text(encoding="utf-8")
    match = re.search(rf"{ts_name} = \[(.*?)\] as const", source, re.S)
    assert match, f"{ts_name} not found in enums.ts"
    ts_values = set(re.findall(r'"([^"]+)"', match.group(1)))
    assert ts_values == {m.value for m in ENUMS[ts_name]}


@pytest.mark.parametrize("ts_name", list(MODELS))
def test_model_fields_match(ts_name: str) -> None:
    source = (TYPES / "models.ts").read_text(encoding="utf-8")
    match = re.search(rf"interface {ts_name} \{{(.*?)\n\}}", source, re.S)
    assert match, f"interface {ts_name} not found in models.ts"
    ts_fields = set(re.findall(r"^\s*(\w+):", match.group(1), re.M))
    assert ts_fields == set(MODELS[ts_name].model_fields)
