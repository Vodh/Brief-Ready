"""ProjectSession: the full session state.

original_text is immutable, and every offset points into it.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.shared.models.decision import Conflict, Decision
from backend.shared.models.enums import LockCategory, OrchestratorState, QuestionState, Status
from backend.shared.models.interpretation import Interpretation
from backend.shared.models.question import Question
from backend.shared.models.requirement import RequirementRecord, utc_now
from backend.shared.models.scenario import Scenario


class LockEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    text: str
    category: LockCategory
    reason: str


class SemanticLock(BaseModel):
    """Built by E09 as a pure function of session state."""

    model_config = ConfigDict(extra="forbid")

    must_implement: list[LockEntry] = Field(default_factory=list)
    must_not_implement: list[LockEntry] = Field(default_factory=list)
    must_not_decide_without_approval: list[LockEntry] = Field(default_factory=list)


class ProjectSession(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    session_id: str = Field(min_length=1)
    original_text: str = Field(min_length=1, frozen=True)
    analysis_text: str
    state: OrchestratorState = OrchestratorState.INPUT
    requirements: list[RequirementRecord] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    interpretations: list[Interpretation] = Field(default_factory=list)
    scenarios: list[Scenario] = Field(default_factory=list)
    conflicts: list[Conflict] = Field(default_factory=list)
    lock: SemanticLock | None = None
    created_at: datetime = Field(default_factory=utc_now)
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    model_used: str | None = None
    used_saved_responses: bool = False  # True when any LLM step used FixtureProvider (rule 10)
    notices: list[str] = Field(default_factory=list)  # plain-language notes for the UI

    @model_validator(mode="after")
    def _integrity(self) -> "ProjectSession":
        # Evidence contract rule 1 & 3: every stored quote is the exact slice of the ORIGINAL text.
        for req in self.requirements:
            if req.span is not None:
                start, end = req.span
                if end > len(self.original_text) or self.original_text[start:end] != req.quote:
                    raise ValueError(
                        f"{req.id}: quote is not the exact original slice at {req.span}"
                    )

        req_ids = _unique([r.id for r in self.requirements], "requirement")
        q_ids = _unique([q.id for q in self.questions], "question")
        _unique([d.id for d in self.decisions], "decision")
        scn_ids = _unique([s.id for s in self.scenarios], "scenario")
        cnf_ids = _unique([c.id for c in self.conflicts], "conflict")

        for q in self.questions:
            _known(q.linked_requirements, req_ids, f"{q.id} links")
            if q.parent_question_id is not None:
                _known([q.parent_question_id], q_ids, f"{q.id} parent")
        answered = {
            q.id
            for q in self.questions
            if q.answer is not None
            and not q.answer.not_decided
            and q.state is QuestionState.ANSWERED
        }
        for r in self.requirements:
            _known(r.linked_questions, q_ids, f"{r.id} links")
            if r.status is Status.CONFIRMED and r.quote is None:
                if not answered.intersection(r.linked_questions):
                    raise ValueError(
                        f"{r.id}: Confirmed by answer, but no linked question is answered"
                    )
        for d in self.decisions:
            _known([d.target_id], req_ids | q_ids | scn_ids | cnf_ids, f"{d.id} target")
        interpreted = [i.requirement_id for i in self.interpretations]
        if len(set(interpreted)) != len(interpreted):
            raise ValueError("at most one interpretation set per requirement")
        _known(interpreted, req_ids, "interpretation")
        for s in self.scenarios:
            _known(s.linked_requirements, req_ids, f"{s.id} links")
        for c in self.conflicts:
            _known(c.item_ids, req_ids | q_ids, f"{c.id} items")
        return self


def _unique(ids: list[str], kind: str) -> set[str]:
    seen = set(ids)
    if len(seen) != len(ids):
        raise ValueError(f"duplicate {kind} ids")
    return seen


def _known(ids: list[str], known: set[str], where: str) -> None:
    missing = [i for i in ids if i not in known]
    if missing:
        raise ValueError(f"{where}: unknown ids {missing}")
