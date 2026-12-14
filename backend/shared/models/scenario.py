"""Scenario cards (E06).

The bank comes first. The LLM only rewords or proposes one extra scenario.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.shared.models.enums import SourceType

SCN_ID_PATTERN = r"^SCN-\d{3,}$"


class ScenarioResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    rule: str = Field(min_length=1)  # business rule recorded if the client picks this response
    follow_up: str | None = None  # the one follow-up question this choice raises


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=SCN_ID_PATTERN)
    origin: Literal["bank", "llm"]
    bank_key: str | None = None
    title: str = Field(min_length=1)
    situation: str = Field(min_length=1)
    responses: list[ScenarioResponse] = Field(min_length=2, max_length=4)
    linked_requirements: list[str] = Field(default_factory=list)
    decision_area: str | None = None
    chosen_response_id: str | None = None
    source_type: SourceType = SourceType.AI_SUGGESTION

    @model_validator(mode="after")
    def _choice(self) -> "Scenario":
        ids = [r.id for r in self.responses]
        if len(set(ids)) != len(ids):
            raise ValueError("scenario response ids must be unique")
        if self.chosen_response_id is not None and self.chosen_response_id not in ids:
            raise ValueError("chosen_response_id must be one of the responses")
        if self.origin == "bank" and not self.bank_key:
            raise ValueError("a bank scenario must name its bank_key")
        return self
