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


class QuestionState(BaseModel):
    """One question a session asked the user, and how it stands."""

    model_config = ConfigDict(frozen=True)

    id: str
    number: int
    title: str
    ask: str
    since: str
    sort: str
    has_act: bool
    is_merge: bool
    pull: Optional[tuple[str, int]]
    pick: Optional[int]
    state: Literal["open", "answered_no_grant", "yes_ended", "yes_given", "done"]


class CardState(BaseModel):
    """How a Work's handover card stands."""

    model_config = ConfigDict(frozen=True)

    state: Literal["none", "waiting", "held", "approved", "choice_open"]
    since: str
    choice: str
    in_advance: bool
    entry_newer: bool


class Step(BaseModel):
    """One thing only the user can do, under the factory's own number."""

    model_config = ConfigDict(frozen=True)

    number: int
    what: str
    check: str
    when: Literal["now", "after"]
    state: Literal["open", "done"]
    listed_again: bool
    since: str


class Pull(BaseModel):
    """One pull request that a Work's reports name."""

    model_config = ConfigDict(frozen=True)

    repo: str
    number: int
    stage: Literal["pull request", "main"]
    since: str


class Pulls(BaseModel):
    """The pull requests a record names, and what could not be read."""

    model_config = ConfigDict(frozen=True)

    found: list[Pull] = []
    bad: list[str] = []
