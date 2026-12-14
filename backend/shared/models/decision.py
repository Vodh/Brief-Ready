"""Decision records (E07) and conflict flags. Decisions are append-only so they can be reversed."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.shared.models.enums import Actor, DecisionAction, SourceType
from backend.shared.models.requirement import utc_now

DEC_ID_PATTERN = r"^DEC-\d{3,}$"
CNF_ID_PATTERN = r"^CNF-\d{3,}$"
TARGET_ID_PATTERN = r"^(REQ|Q|SCN|CNF)-\d{3,}$"  # SCN: scenario choice, CNF: dismissal


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=DEC_ID_PATTERN)
    action: DecisionAction
    target_id: str = Field(pattern=TARGET_ID_PATTERN)
    actor: Actor = Actor.USER
    source_type: SourceType
    timestamp: datetime = Field(default_factory=utc_now)
    before: str | None = None
    after: str | None = None
    note: str | None = None
    reverts: str | None = Field(default=None, pattern=DEC_ID_PATTERN)


class Conflict(BaseModel):
    """Two or more items that cannot all be true. Ask the client, don't guess."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=CNF_ID_PATTERN)
    item_ids: list[str] = Field(min_length=2)
    description: str = Field(min_length=1)
    resolved: bool = False
    resolution_decision_id: str | None = Field(default=None, pattern=DEC_ID_PATTERN)
