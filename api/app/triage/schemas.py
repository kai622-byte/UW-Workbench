"""Shapes only triage's routes return (contract section 7 lets a lane define these, built
from the contract's shapes). Anything another lane reads is the contract's: `ScoreOut`,
`ReasonOut`, `HitRatioOut`, `ScoreSettingsOut`, `ProfitabilityRowOut`."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.enums import EvaluationTrigger, ScoreState, Tier, Verdict
from app.schemas import (
    HitRatioOut,
    IndustryOut,
    ProfitabilityRowOut,
    ScoreOut,
    ScoreSettingsIn,
    ScoreSettingsOut,
    UserSummary,
    VersionOut,
)

LineTier = Literal["attractive", "caution", "adverse", "note", "none"]


class PassageRef(BaseModel):
    id: uuid.UUID
    locator: str | None = None
    text: str
    context: str | None = None


class FactReadOut(BaseModel):
    field: str
    status: str | None
    fact_id: uuid.UUID | None = None


class RuleAppliedOut(BaseModel):
    """A rule that applied, with its passage and the facts it read."""

    rule_id: uuid.UUID
    name: str
    rule_set: str
    outcome: str
    tier: LineTier
    word: str  # Attractive, Caution, Adverse, Note, Decline suggested
    message: str
    wording: str  # the rule in plain words, written by code
    passage: PassageRef | None
    subjects: list[str]
    facts: list[FactReadOut]
    points: Decimal | None  # signed: what it moved appetite fit by
    counted: bool  # false when its passage was already counted


class LineProfitabilityOut(BaseModel):
    tier: str | None
    points: Decimal | None
    note: str | None
    row: dict[str, str | None] | None
    why_none: str | None
    lowest: bool


class TriageLineOut(BaseModel):
    line: str
    label: str
    tier: LineTier
    decline_suggested: bool
    rules: list[RuleAppliedOut]
    governing_state: str | None
    governing_state_facts: list[FactReadOut]
    profitability: LineProfitabilityOut


class UnevaluatedOut(BaseModel):
    rule_id: uuid.UUID
    name: str
    outcome: str
    word: str
    line: str | None
    missing_fields: list[str]


class MissingOut(BaseModel):
    field: str
    label: str
    rules: int
    blocks_decline: bool


class EnterableOut(BaseModel):
    """A missing value a person can give here (`enter_value`)."""

    path: str
    label: str
    kind: str  # text, money, integer, date, choice
    hint: str | None = None
    choices: list[str] = []
    # It has a value the rules cannot use (a SIC code not in the mapping): it is corrected
    # on the review screen, not entered here.
    has_value: bool = False
    value: str | None = None


class TriageNoteOut(BaseModel):
    text: str
    passage: PassageRef | None


class LikelihoodOut(BaseModel):
    """The likelihood to bind (P23): a level from the hit-ratio factor, with the counts."""

    level: str | None
    level_words: str
    words: str
    helps: bool | None
    since: date
    until: date
    days_to_effective_date: int | None
    hit_ratio: HitRatioOut


class EarlierScoreOut(BaseModel):
    id: uuid.UUID
    state: ScoreState
    value: Decimal | None
    tier: Tier
    computed_at: datetime
    trigger: EvaluationTrigger | None
    appetite_version: int | None
    settings_version: int | None


class TriageOut(BaseModel):
    """The Triage topic: the score, explained in two parts (contract section 6)."""

    score: ScoreOut | None
    waiting: str | None  # why triage has not run yet
    lines: list[TriageLineOut] = []
    submission_rules: list[RuleAppliedOut] = []
    unevaluated: list[UnevaluatedOut] = []
    missing: list[MissingOut] = []
    enterable: list[EnterableOut] = []
    notes: list[TriageNoteOut] = []
    likelihood: LikelihoodOut | None = None
    facts_read: dict[str, int] = {}
    industry: IndustryOut | None = None
    industry_missing: str | None = None
    appetite_version: int | None = None
    settings_version: int | None = None
    appetite_is_current: bool = True
    settings_is_current: bool = True
    how_worked_out: list[str] = []
    profitability_synthetic: bool | None = None
    my_feedback: Verdict | None = None
    earlier: list[EarlierScoreOut] = []


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=4000)


class EnterValueIn(BaseModel):
    path: str = Field(min_length=1, max_length=200)
    value: str | int | float | bool | None


class RescoreAllOut(BaseModel):
    rescored: int


# -- the CUO view ------------------------------------------------------------------------


class SettingsVersionOut(BaseModel):
    version: VersionOut
    settings: ScoreSettingsOut
    words: list[str]
    blockers: list[str] = []


class SettingsOverviewOut(BaseModel):
    current: SettingsVersionOut | None
    # The draft or submitted version waiting to become current, if any.
    waiting: SettingsVersionOut | None
    earlier: list[VersionOut]
    can_edit: bool


class SettingsDraftIn(ScoreSettingsIn):
    pass


class ProfitabilityLoadOut(BaseModel):
    id: uuid.UUID
    filename: str
    loaded_by: UserSummary | None
    loaded_at: datetime
    synthetic: bool
    row_count: int
    is_current: bool


class ProfitabilityRowNamed(ProfitabilityRowOut):
    # The industry type's name in the current appetite guide, when it has one.
    industry_type_name: str | None = None


class ProfitabilityPage(BaseModel):
    load: ProfitabilityLoadOut | None
    items: list[ProfitabilityRowNamed]
    total: int
    page: int
    page_size: int
    tiers: list[str]
    states: list[str]
    # Tier labels the current score settings give no points to.
    tiers_without_points: list[str] = []


class ProfitabilityHistoryOut(BaseModel):
    loads: list[ProfitabilityLoadOut]


class IndustryTypesOut(BaseModel):
    """The industry types of the current appetite version, for the queue's filter."""

    items: list[IndustryOut]
