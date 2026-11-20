"""Shapes only triage's routes return (contract section 7 lets a lane define these, built
from the contract's shapes). Anything another lane reads is the contract's: `ScoreOut`,
`ReasonOut`, `HitRatioOut`, `ScoreSettingsOut`, `ProfitabilityRowOut`."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.enums import EvaluationTrigger, Line, ScoreState, Tier, Verdict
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


class GroupRecordOut(BaseModel):
    """A broker's, office's or industry type's hit ratio, with its own counts."""

    by: Literal["broker", "office", "industry_type"]
    label: str
    key: str | None = None
    name: str | None
    binds: int
    quotes: int
    ratio: Decimal | None
    adjusted_ratio: Decimal | None
    enough_history: bool
    level: str | None
    unknown: bool = False  # the submission has no office or industry type


class HitRatiosOut(BaseModel):
    by: Literal["broker", "office", "industry_type"]
    items: list[GroupRecordOut]
    book_binds: int
    book_quotes: int
    book_average: Decimal | None
    book_synthetic: int
    min_quotes: int
    k: Decimal
    since: date
    until: date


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
    # The broker's, the office's and the industry type's records (m5c-triage).
    records: list[GroupRecordOut] = []
    # The likelihood model the score used or tried, with each input and its value (D6).
    model: dict[str, object] | None = None


class EarlierScoreOut(BaseModel):
    id: uuid.UUID
    state: ScoreState
    value: Decimal | None
    tier: Tier
    computed_at: datetime
    trigger: EvaluationTrigger | None
    appetite_version: int | None
    settings_version: int | None


class DroppedLineOut(BaseModel):
    line: str
    label: str
    reason: str
    user: str | None = None
    at: datetime | None = None


class AssignedByOut(BaseModel):
    rule_ordinal: int | None
    rule: str | None
    at: datetime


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
    # Lines a person dropped (DP10): on the file, out of the tier, score and missing list.
    dropped: list[DroppedLineOut] = []
    # The assignment rule that assigned the current underwriter, when one did (DP7).
    assigned_by: AssignedByOut | None = None
    # The playbook version the score read, and each passage it flagged (D4).
    playbook_version: int | None = None
    playbook_flags: list[dict[str, object]] = []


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


class LineIn(BaseModel):
    line: str = Field(min_length=1, max_length=40)
    reason: str | None = Field(default=None, max_length=4000)


# -- assignment rules (DP7) ------------------------------------------------------------


class AssignmentRuleIn(BaseModel):
    line: Line | None = None
    industry_segment: str | None = Field(default=None, max_length=200)
    industry_type_key: str | None = Field(default=None, max_length=80)
    state: str | None = Field(default=None, max_length=2)
    broker_id: uuid.UUID | None = None
    assign_to_user_id: uuid.UUID | None = None
    team: list[uuid.UUID] | None = Field(default=None, max_length=50)
    active: bool = True


class AssignmentRulesIn(BaseModel):
    rules: list[AssignmentRuleIn] = Field(max_length=50)


class AssignmentRuleOut(AssignmentRuleIn):
    id: uuid.UUID
    ordinal: int
    words: str  # the rule in plain words, written by code
    assigned: int  # how many submissions it has assigned


class NamedOption(BaseModel):
    id: str
    name: str


class AssignmentRulesOut(BaseModel):
    rules: list[AssignmentRuleOut]
    underwriters: list[NamedOption]
    brokers: list[NamedOption]
    industry_types: list[IndustryOut]
    segments: list[str]
    can_manage: bool


# -- the likelihood model (D6) ---------------------------------------------------------


class ModelInputOut(BaseModel):
    name: str
    label: str
    words: str  # the input's terms in plain words, written by code


class ModelVersionOut(BaseModel):
    version: VersionOut
    name: str
    description: str
    fitted_on: dict[str, object]
    synthetic: bool
    intercept: str
    inputs: list[ModelInputOut]
    hit_ratio: dict[str, object] | None
    filename: str | None
    sha256: str | None
    blockers: list[str] = []


class LikelihoodModelsOut(BaseModel):
    current: ModelVersionOut | None
    waiting: ModelVersionOut | None
    earlier: list[VersionOut]
    can_edit: bool


# -- replays ---------------------------------------------------------------------------


class ReplayIn(BaseModel):
    # kind -> version id: appetite_rules, playbook, score_settings, bind_model.
    versions: dict[str, uuid.UUID] = Field(min_length=1, max_length=4)
    scope: Literal["open_book", "closed_history"] = "closed_history"


class ReplayVersionOut(BaseModel):
    kind: str
    kind_words: str
    id: uuid.UUID
    number: int
    status: str


class ReplayRunOut(BaseModel):
    id: uuid.UUID
    scope: str
    status: str
    ran_at: datetime
    requested_by: UserSummary | None
    versions: list[ReplayVersionOut]
    counts: dict[str, object]


class ReplaysOut(BaseModel):
    runs: list[ReplayRunOut]
    replayable: list[ReplayVersionOut]
    can_run: bool


class ReplayRowOut(BaseModel):
    submission_id: uuid.UUID
    reference: str
    insured: str
    state: ScoreState
    value: Decimal | None
    tier: Tier
    rank: int
    current_state: str
    current_value: Decimal | None
    current_tier: str
    current_rank: int
    outcome: str | None
    reasons: list[dict[str, object]] = []


class ReplayPage(BaseModel):
    run: ReplayRunOut
    items: list[ReplayRowOut]
    total: int
    page: int
    page_size: int


class CalibrationMemoOut(BaseModel):
    for_week: date
    written_at: datetime
    sections: list[dict[str, object]]


# -- the triage design assistant -------------------------------------------------------


class AssistantRuleOut(BaseModel):
    id: uuid.UUID
    words: str  # the rule in plain words, written by code
    decision: str


class AssistantMessageOut(BaseModel):
    id: uuid.UUID
    author: str  # user or model
    who: str | None
    body: str
    at: datetime
    files: list[str] = []
    rules: list[AssistantRuleOut] = []
    notes: list[str] = []
    settings: dict[str, str] = {}
    settings_version: int | None = None
    problems: list[str] = []
    replay: ReplayRunOut | None = None


class AssistantOut(BaseModel):
    version: VersionOut | None
    state: str  # idle, replying, failed
    failure: str | None = None
    messages: list[AssistantMessageOut] = []
    blockers: list[str] = []
    undecided: int = 0
    can_start: bool
    can_post: bool


class AssistantMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
