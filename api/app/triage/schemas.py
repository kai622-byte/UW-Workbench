"""Shapes only triage's routes return (contract section 7 lets a lane define these, built
from the contract's shapes). Anything another lane reads is the contract's: `ScoreOut`,
`ReasonOut`, `HitRatioOut`, `ScoreSettingsOut`, `ProfitabilityRowOut`. The Triage topic
answers the three readings of depth contract section 20: the tier, the score and the
likelihood_to_bind."""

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

# A line's or a rule's tier: the appetite guide's four, or unknown (depth contract T1).
LineTier = Literal["preferred", "considered", "undesirable", "na", "none"]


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
    word: str  # Preferred, Considered, N/A, Undesirable, Note, Decline suggested
    message: str
    wording: str  # the rule in plain words, written by code
    passage: PassageRef | None
    # The rule applies to the submission itself (a decline there is "Decline suggested").
    on_submission: bool = False
    subjects: list[str]
    facts: list[FactReadOut]


class PremiumOut(BaseModel):
    """A line's expiring premium as held: a weight for the tier and nothing else (T6)."""

    amount: Decimal
    source: str | None = None
    estimated: bool = False
    # A reader's figure no person has confirmed weighs as soon as it arrives (T9).
    confirmed: bool = True
    fact_id: uuid.UUID | None = None


class TriageLineOut(BaseModel):
    line: str
    label: str
    tier: LineTier
    word: str = ""
    decline_suggested: bool
    rules: list[RuleAppliedOut]
    governing_state: str | None
    governing_state_facts: list[FactReadOut]
    # Its value and weight in the submission's average, or why it is left out of it.
    value: Decimal | None = None
    weight: Decimal | None = None
    left_out: str | None = None
    premium: PremiumOut | None = None


class TierLineOut(BaseModel):
    line: str
    label: str
    tier: LineTier
    word: str
    value: Decimal
    weight: Decimal


class LeftOutOut(BaseModel):
    line: str
    label: str
    why: str  # N/A, no tier, dropped


class TierOut(BaseModel):
    """The submission's appetite tier: the average of its lines' tiers (T5, T6)."""

    tier: LineTier
    word: str
    value: Decimal | None
    weighted: bool
    why_not_weighted: str | None = None
    estimates: int = 0
    unconfirmed: int = 0
    lines: list[TierLineOut] = []
    left_out: list[LeftOutOut] = []
    words: str


class SpottedOut(BaseModel):
    id: uuid.UUID
    colour: str
    statement: str
    quote: str | None = None
    page: int | None = None
    document_id: uuid.UUID | None = None
    status: str
    evidence: str
    counts: bool
    confirmed_by: str | None = None
    reason: str | None = None


class FlagRuleOut(BaseModel):
    rule_id: uuid.UUID
    name: str
    message: str
    subjects: list[str | None] = []


class PlaybookFlagOut(BaseModel):
    """A playbook passage the flag score counted, or listed as moving nothing (T12, T13)."""

    key: str
    colour: str | None  # red or green; none when nothing on the passage counts
    colour_words: str
    passage: dict[str, object] | None
    passage_words: str
    rules: list[FlagRuleOut] = []
    spotted: list[SpottedOut] = []
    points: Decimal | None = None
    counted: bool
    statement: str
    confirmation: str


class FlagScoreOut(BaseModel):
    """The flag score: 50 moved by the playbook's flags, and what it rests on (T20)."""

    start: Decimal
    value: Decimal
    playbook_version: int | None = None
    read_at: datetime | None = None
    passages: list[PlaybookFlagOut] = []
    words: str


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
    # The person may give it as their own estimate (a line's expiring premium, T8).
    may_be_estimated: bool = False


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


class LikelihoodToBindOut(BaseModel):
    """The likelihood to bind (T18): a level from the broker's record, or from the likelihood
    model when one is approved, with the counts. Part of the score only when the hit
    ratio is ticked (`in_score`)."""

    level: str | None
    level_words: str
    words: str
    helps: bool | None
    since: date
    until: date
    days_to_effective_date: int | None
    min_quotes: int | None = None
    hit_ratio: HitRatioOut
    # The broker's, the office's and the industry type's records.
    records: list[GroupRecordOut] = []
    # The likelihood model tried, with each input and its value (D6).
    model: dict[str, object] | None = None
    in_score: bool = False


class EarlierScoreOut(BaseModel):
    id: uuid.UUID
    state: ScoreState
    value: Decimal | None
    tier: Tier
    structure: int = 1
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
    """The Triage topic: the three readings apart (depth contract section 20). A score
    kept from the earlier structure is shown as kept (`earlier_structure` says so), with
    its number, its tier in the earlier words and its reasons."""

    score: ScoreOut | None
    waiting: str | None  # why triage has not run yet
    structure: int | None = None
    earlier_structure: str | None = None
    tier: TierOut | None = None
    flags: FlagScoreOut | None = None
    lines: list[TriageLineOut] = []
    submission_rules: list[RuleAppliedOut] = []
    unevaluated: list[UnevaluatedOut] = []
    missing: list[MissingOut] = []
    enterable: list[EnterableOut] = []
    notes: list[TriageNoteOut] = []
    likelihood_to_bind: LikelihoodToBindOut | None = None
    facts_read: dict[str, int] = {}
    industry: IndustryOut | None = None
    industry_missing: str | None = None
    appetite_version: int | None = None
    settings_version: int | None = None
    appetite_is_current: bool = True
    settings_is_current: bool = True
    how_worked_out: list[str] = []
    my_feedback: Verdict | None = None
    earlier: list[EarlierScoreOut] = []
    # Lines a person dropped (DP10): on the file, out of the tier, score and missing list.
    dropped: list[DroppedLineOut] = []
    # The assignment rule that assigned the current underwriter, when one did (DP7).
    assigned_by: AssignedByOut | None = None
    # The playbook version the score read.
    playbook_version: int | None = None


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=4000)


class EnterValueIn(BaseModel):
    path: str = Field(min_length=1, max_length=200)
    value: str | int | float | bool | None
    # The person's own estimate (depth contract T8): refused on a field that takes none.
    estimated: bool = False


class RescoreAllOut(BaseModel):
    rescored: int


# -- the CUO view ------------------------------------------------------------------------


class SettingsVersionOut(BaseModel):
    version: VersionOut
    settings: ScoreSettingsOut
    words: list[str]
    blockers: list[str] = []
    # A draft of the earlier structure is edited from these: structure 2's first values
    # with the numbers both structures hold (editing it makes it structure 2).
    starts_from: ScoreSettingsOut | None = None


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
    # The other side is a score kept from the earlier structure: shown by its order only.
    current_kept: bool = False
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
