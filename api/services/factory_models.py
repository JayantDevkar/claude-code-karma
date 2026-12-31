"""The shapes of the factory view."""

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict


class Item(BaseModel):
    """One row of a Work's record."""

    model_config = ConfigDict(frozen=True)

    id: str
    kind: str
    v: int
    at: str
    role: str
    session: str
    repo: Optional[str]
    ref: Optional[str]
    line: str
    body: dict[str, Any]


class Reading(BaseModel):
    """What one look at a Work's record gave."""

    model_config = ConfigDict(frozen=True)

    state: Literal["read", "none", "not_read"]
    why: str = ""
    items: list[Item] = []
    changed_at: Optional[float] = None
