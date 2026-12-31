"""The shapes of the factory view."""

from datetime import datetime
from typing import Annotated, Any, Literal, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict


def writable(text: str) -> str:
    """Text that can always be written as JSON: a lone surrogate becomes "?"."""
    return text.encode("utf-8", "replace").decode("utf-8")


# Every string of the view is cleaned here, whatever source it came from
Text = Annotated[str, AfterValidator(writable)]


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
    # Recorded by its own item, not only listed by a handover entry
    own: bool = False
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
    main_without_pull: bool = False


LeadState = Literal["working", "idle", "waits_for_you", "ended", "not_known"]


class ManagerView(BaseModel):
    """Whether the manager session runs, and when it says it last checked."""

    model_config = ConfigDict(frozen=True)

    state: Literal["watching", "quiet", "stopped", "not_known"]
    name: Text = ""
    last_check: Optional[datetime] = None
    says: Literal[True] = True


class PullRef(BaseModel):
    """The pull request that a need is about."""

    model_config = ConfigDict(frozen=True)

    repo: Text
    number: int
    state: Literal["draft", "open", "not_read"]
    link: Text


class Need(BaseModel):
    """One thing that needs the user."""

    model_config = ConfigDict(frozen=True)

    id: Text
    handle: Text
    kind: Literal["card", "step", "review", "yes", "choice", "prompt", "unstored"]
    act: Text
    work_key: Text
    work_name: Text
    since: Optional[datetime]
    since_known: bool
    goes_to: Text
    blocks: bool
    confirmed: bool
    pick: Text = ""
    pr: Optional[PullRef] = None


class LeadView(BaseModel):
    """The lead session of a Work."""

    model_config = ConfigDict(frozen=True)

    state: LeadState
    raw_state: Text
    session: Optional[Text]
    stale: bool
    at_prompt: bool


class StageView(BaseModel):
    """How far a Work has come."""

    model_config = ConfigDict(frozen=True)

    step: int
    known: bool
    note: Literal["none", "in_advance", "held", "choice_open", "stopped", "closed", "not_read"]
    prs: int
    entry_newer: bool


class AgentView(BaseModel):
    """The agents under a lead."""

    model_config = ConfigDict(frozen=True)

    state: Literal["working", "none", "not_known"]
    role: Text = ""
    since: Optional[datetime] = None
    last_wrote: Optional[datetime] = None
    more: int = 0


class NextView(BaseModel):
    """What comes next for a Work."""

    model_config = ConfigDict(frozen=True)

    text: Text
    need_id: Optional[Text]
    inferred: bool


class Row(BaseModel):
    """One Work on the page."""

    model_config = ConfigDict(frozen=True)

    work_key: Text
    name: Text
    title: Text
    repo: Text
    record: Literal["read", "none", "not_read"]
    lead: LeadView
    stage: StageView
    agent: AgentView
    next: NextView
    later: list[Text]
    yes_given: int


class Unchecked(BaseModel):
    """Asks of a resting Work that name no stored question."""

    model_config = ConfigDict(frozen=True)

    work_key: Text
    work_name: Text
    count: int


class Resting(BaseModel):
    """The open Works with no row."""

    model_config = ConfigDict(frozen=True)

    works: int
    unchecked: list[Unchecked]
    works_not_read: int


class NotRead(BaseModel):
    """A source that could not be read, and why."""

    model_config = ConfigDict(frozen=True)

    source: Literal["board", "needs", "record", "code host", "lead", "manager"]
    work_key: Optional[Text]
    why: Text


class FactoryView(BaseModel):
    """The whole answer of the factory view."""

    model_config = ConfigDict(frozen=True)

    read_at: datetime
    installed: bool
    works: Optional[int]
    reading: list[Text]
    not_read: list[NotRead]
    sources: dict[str, datetime]
    manager: ManagerView
    needs: list[Need]
    rows: list[Row]
    more_rows: int
    resting: Resting
    setup_cards: Literal["not_visible"] = "not_visible"


class Sourced(BaseModel):
    """One source's answer, the time of its last success, and its last failure."""

    model_config = ConfigDict(frozen=True)

    value: Any = None
    good_at: Optional[datetime] = None
    why: str = ""


class Inputs(BaseModel):
    """Everything the view is joined from."""

    model_config = ConfigDict(frozen=True)

    now: datetime
    installed: bool
    board: Sourced
    manager_find: Sourced
    manager_notes: Optional[str]
    records: dict[str, Reading]
    diaries: dict[str, Sourced]
    hosts: dict[tuple[str, int], Sourced]
    reading: list[str]
