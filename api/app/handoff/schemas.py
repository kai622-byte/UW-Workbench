"""Shapes only the hand-off's routes return (contract section 7 lets a lane define these,
built from the contract's shapes: `EndorsementOut`, `EndorsementSelectionOut`,
`OutcomeOut`)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.enums import Line
from app.schemas import EndorsementOut, EndorsementSelectionOut, OutcomeOut, UserSummary


class RecommendedBy(BaseModel):
    """The rule that recommended an endorsement, worded by code from the rule itself."""

    rule_id: uuid.UUID
    name: str
    wording: str
    message: str
    version_number: int


class SelectionView(BaseModel):
    selection: EndorsementSelectionOut
    name: str  # "Endorsement 4", or its title once loaded
    rule: RecommendedBy | None
    changed_by: UserSummary | None


class LineEndorsements(BaseModel):
    line: Line
    label: str
    # Selected first, then the recommendations a person removed, each by code.
    selections: list[SelectionView]
    # Fields missing for rules that could not be evaluated on this line: when present the
    # recommendations for the line are incomplete, not empty.
    could_not_evaluate: list[str]
    could_not_evaluate_labels: list[str]


class HandedOff(BaseModel):
    by: UserSummary | None
    at: datetime
    note: str | None
    endorsements: dict[str, list[str]]


class HandoffOut(BaseModel):
    """The Endorsements and hand-off topic and the Outcomes topic of one submission."""

    # The endorsement rules version the current recommendations came from, if any ran.
    version_number: int | None
    version_is_current: bool
    current_version_number: int | None
    ran_at: datetime | None
    waiting: str | None  # why there are no recommendations yet
    stale: list[str]  # attention items saying the endorsement selection may not hold
    lines: list[LineEndorsements]
    catalogue: list[EndorsementOut]
    handed_off: HandedOff | None
    outcomes: list[OutcomeOut]


class ChangeWords(BaseModel):
    line: Line
    code: str
    words: str


class RerunOut(BaseModel):
    """What running the recommendations again changed."""

    version_number: int
    newly_recommended: list[ChangeWords]
    no_longer_recommended: list[ChangeWords]
    kept: list[ChangeWords]
    handoff: HandoffOut


class HandOffIn(BaseModel):
    note: str | None = Field(default=None, max_length=4000)


# -- the CUO view: the endorsement rules as a grid ---------------------------------------


class GridCell(BaseModel):
    line: Line
    codes: list[str]


class GridRow(BaseModel):
    industry_type: str
    name: str
    segment: str | None
    cells: list[GridCell]


class EndorsementGridOut(BaseModel):
    version_id: uuid.UUID | None
    version_number: int | None
    version_status: str | None
    lines: list[Line]
    line_labels: dict[str, str]
    rows: list[GridRow]
    # Rules that are not one cell of the grid (another field, or more than one condition),
    # counted so nothing is hidden.
    other_rules: int
    catalogue: list[EndorsementOut]
