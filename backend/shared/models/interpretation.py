"""Parallel Reality (E05): 2-3 readings of one Unclear item.

All readings are ai_suggestion until the user chooses one.
"""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.shared.models.enums import SourceType
from backend.shared.models.requirement import REQ_ID_PATTERN


class InterpretationOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    description: str = Field(min_length=1)
    consequences: list[str] = Field(default_factory=list)
    follow_up: str | None = None  # the one question this reading raises, asked if it is chosen


class Interpretation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str = Field(pattern=REQ_ID_PATTERN)
    options: list[InterpretationOption] = Field(min_length=2, max_length=3)
    chosen_option_id: str | None = None
    source_type: SourceType = SourceType.AI_SUGGESTION

    @model_validator(mode="after")
    def _choice(self) -> "Interpretation":
        ids = [o.id for o in self.options]
        if len(set(ids)) != len(ids):
            raise ValueError("interpretation option ids must be unique")
        if self.chosen_option_id is not None and self.chosen_option_id not in ids:
            raise ValueError("chosen_option_id must be one of the options")
        if self.chosen_option_id is None and self.source_type is not SourceType.AI_SUGGESTION:
            raise ValueError("until a reading is chosen it stays an ai_suggestion")
        return self
