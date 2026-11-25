"""The shapes the CUO view's routes answer with (`app.routers.config`), built from the
records: versions with their counts, rules worded by code, the catalogue a rule form
reads, a version's industry mapping and notes, and the added fields."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import approval
from app.enums import (
    ConfigKind,
    Decision,
    Line,
    RoleKey,
    RuleOutcome,
    RuleSubject,
    VersionStatus,
)
from app.models import (
    Approval,
    ConfigVersion,
    CustomField,
    GuideNote,
    IndustryType,
    Role,
    Rule,
    SicMapping,
    User,
)
from app.people import user_summary
from app.rules import versions
from app.rules.vocabulary import Vocabulary, vocabulary
from app.rules.wording import word_rule
from app.schemas import (
    ApprovalOut,
    CustomFieldOut,
    IndustryTypeOut,
    NoteOut,
    RuleOut,
    SicMappingOut,
    VersionOut,
)

# -- shapes only these routes return (contract section 7 allows a lane its own) --------


class ConfigOverview(BaseModel):
    owner_title: str
    approver_title: str
    waiting: int


class VersionDetail(VersionOut):
    rule_count: int = 0
    undecided: int = 0
    rejected: int = 0
    note_count: int = 0
    sic_codes: int = 0
    industry_types: int = 0
    # Why it cannot be submitted yet; empty when it can (a draft) or when not a draft.
    blockers: list[str] = Field(default_factory=list)


class RuleRow(RuleOut):
    # Submissions it fired on in their current run; only for the current version.
    fired_on: int | None = None


class RulePage(BaseModel):
    items: list[RuleRow]
    total: int
    page: int
    page_size: int
    sets: list[str]


class CatalogueFieldOut(BaseModel):
    key: str
    label: str
    kind: str
    subjects: list[RuleSubject]
    lines: list[Line]
    choices: list[str]
    comparisons: list[str]
    added: bool
    active: bool
    description: str


class CatalogueOut(BaseModel):
    fields: list[CatalogueFieldOut]
    industry_types: list[IndustryTypeOut]
    endorsements: list[str]


class MappingOut(BaseModel):
    industry_types: list[IndustryTypeOut]
    sic_codes: list[SicMappingOut]


# -- builders ---------------------------------------------------------------------------


def version_out(db: Session, version: ConfigVersion) -> VersionOut:
    """A version with who made it and each round of its approval."""
    rounds = db.scalars(
        select(Approval)
        .where(
            Approval.version_id == version.id,
            Approval.organisation_id == version.organisation_id,
        )
        .order_by(Approval.round)
    ).all()
    return VersionOut(
        id=version.id,
        kind=version.kind,
        number=version.number,
        status=version.status,
        origin=version.origin,
        based_on_version_id=version.based_on_version_id,
        created_by=user_summary(db, version.created_by_user_id, version.organisation_id),
        created_at=version.created_at,
        approved_at=version.approved_at,
        approvals=[
            ApprovalOut(
                id=a.id,
                round=a.round,
                submitted_by=user_summary(db, a.submitted_by_user_id, version.organisation_id),
                submitted_at=a.submitted_at,
                submitter_note=a.submitter_note,
                decision=a.decision,
                decided_by=user_summary(db, a.decided_by_user_id, version.organisation_id),
                decided_at=a.decided_at,
                comment=a.comment,
            )
            for a in rounds
        ],
    )


def _count(db: Session, model: Any, version: ConfigVersion) -> int:
    return len(db.scalars(select(model.id).where(model.version_id == version.id)).all())


def version_detail(db: Session, version: ConfigVersion) -> VersionDetail:
    """A version with its counts and, for a draft, why it cannot be submitted yet."""
    rules = db.scalars(select(Rule.decision).where(Rule.version_id == version.id)).all()
    is_rules = version.kind in versions.RULE_KINDS
    blockers: list[str] = []
    if version.status == VersionStatus.DRAFT:
        blockers = approval.READY[ConfigKind(version.kind)](db, version)
    return VersionDetail(
        **version_out(db, version).model_dump(),
        rule_count=len(rules),
        undecided=sum(1 for d in rules if d == Decision.UNDECIDED),
        rejected=sum(1 for d in rules if d == Decision.REJECTED),
        note_count=_count(db, GuideNote, version) if is_rules else 0,
        sic_codes=_count(db, SicMapping, version),
        industry_types=_count(db, IndustryType, version),
        blockers=blockers,
    )


def version_details(db: Session, user: User, kind: ConfigKind | None) -> list[VersionDetail]:
    """Every version of the organisation (of one kind, if given), newest first."""
    query = select(ConfigVersion).where(ConfigVersion.organisation_id == user.organisation_id)
    if kind is not None:
        query = query.where(ConfigVersion.kind == kind)
    found = db.scalars(query.order_by(ConfigVersion.kind, ConfigVersion.number.desc())).all()
    return [version_detail(db, v) for v in found]


def rule_row(db: Session, vocab: Vocabulary, rule: Rule, fired: int | None = None) -> RuleRow:
    """A rule, worded by code, with how many submissions it fired on when given."""
    endorsement = vocab.endorsement_by_id(rule.endorsement_id)
    return RuleRow(
        id=rule.id,
        version_id=rule.version_id,
        ordinal=rule.ordinal,
        name=rule.name,
        rule_set=rule.rule_set,
        applies_to=rule.applies_to,
        line=rule.line,
        conditions=rule.conditions,
        outcome=rule.outcome,
        message=rule.message,
        points=rule.points,
        endorsement_code=endorsement.code if endorsement else None,
        passage_id=rule.passage_id,
        origin=rule.origin,
        decision=rule.decision,
        edited=rule.edited,
        decided_by=user_summary(db, rule.decided_by_user_id, rule.organisation_id),
        decided_at=rule.decided_at,
        wording=word_rule(vocab, rule),
        fired_on=fired,
    )


def role_title(db: Session, user: User, key: RoleKey) -> str:
    """The title the organisation gives a role, or one made from its key."""
    found = db.scalar(
        select(Role.name).where(Role.organisation_id == user.organisation_id, Role.key == key)
    )
    return found or key.value.replace("_", " ").capitalize()


def overview(db: Session, user: User) -> ConfigOverview:
    """The titles the view is headed with, and how many versions wait for approval."""
    return ConfigOverview(
        owner_title=role_title(db, user, RoleKey.CONFIGURATION_OWNER),
        approver_title=role_title(db, user, RoleKey.CONFIGURATION_APPROVER),
        waiting=len(approval.waiting(db, user.organisation_id)),
    )


def mapping(db: Session, version: ConfigVersion) -> MappingOut:
    """An appetite version's industry types and SIC codes."""
    return MappingOut(
        industry_types=[
            IndustryTypeOut.model_validate(i)
            for i in db.scalars(
                select(IndustryType)
                .where(IndustryType.version_id == version.id)
                .order_by(IndustryType.segment, IndustryType.name)
            )
        ],
        sic_codes=[
            SicMappingOut.model_validate(m)
            for m in db.scalars(
                select(SicMapping)
                .where(SicMapping.version_id == version.id)
                .order_by(SicMapping.sic_code)
            )
        ],
    )


_SORTS = {"ordinal", "name", "rule_set", "line", "outcome", "points", "decision", "fired_on"}


def rule_page(
    db: Session,
    user: User,
    version: ConfigVersion,
    *,
    q: str | None,
    rule_set: str | None,
    outcome: RuleOutcome | None,
    line: Line | None,
    decision: Decision | None,
    sort: str,
    order: Literal["asc", "desc"],
    page: int,
    page_size: int,
) -> RulePage:
    """A version's rules: search, filters, sorting and pages, each worded by code. For
    the current version, how many submissions each fired on."""
    vocab = vocabulary(db, user.organisation_id, version)
    # In the version's own order, which the sort below keeps among rules it finds equal:
    # a rule changed between two pages of an export still stands in one place.
    every = db.scalars(
        select(Rule).where(Rule.version_id == version.id).order_by(Rule.ordinal)
    ).all()
    counts = (
        versions.fired_counts(db, version) if version.status == VersionStatus.APPROVED else None
    )
    rows = [rule_row(db, vocab, r, None if counts is None else counts.get(r.id, 0)) for r in every]
    if q and q.strip():
        needle = q.strip().casefold()
        rows = [
            r
            for r in rows
            if any(needle in t.casefold() for t in (r.name, r.rule_set, r.message, r.wording))
        ]
    if rule_set:
        rows = [r for r in rows if r.rule_set == rule_set]
    if outcome:
        rows = [r for r in rows if r.outcome == outcome]
    if line:
        rows = [r for r in rows if r.line == line]
    if decision:
        rows = [r for r in rows if r.decision == decision]
    key = sort if sort in _SORTS else "ordinal"

    def sort_key(row: RuleRow) -> tuple[bool, Any]:
        value = getattr(row, key)
        if value is None:
            return (True, "")
        return (False, value if isinstance(value, int | Decimal) else str(value).casefold())

    rows.sort(key=sort_key, reverse=order == "desc")
    start = (page - 1) * page_size
    return RulePage(
        items=rows[start : start + page_size],
        total=len(rows),
        page=page,
        page_size=page_size,
        sets=sorted({r.rule_set for r in every}),
    )


def notes(db: Session, version: ConfigVersion) -> list[NoteOut]:
    """A version's notes, oldest first."""
    return [
        NoteOut.model_validate(n)
        for n in db.scalars(
            select(GuideNote)
            .where(GuideNote.version_id == version.id)
            .order_by(GuideNote.created_at)
        )
    ]


def catalogue(
    db: Session,
    user: User,
    version: ConfigVersion | None,
    applies_to: RuleSubject | None,
    line: Line | None,
) -> CatalogueOut:
    """The fields a rule may test, with the comparisons each takes and its choices, for
    the rule form; with a version, also that draft's proposed fields. Given what a rule
    applies to (and its line), only the fields such a rule may test."""
    vocab = vocabulary(db, user.organisation_id, version)
    out = []
    for found in vocab.fields.values():
        if applies_to is not None and vocab.field(applies_to, found.key, line) is None:
            continue
        comparisons = [
            c
            for c in (
                "equals",
                "is_not",
                "is_one_of",
                "is_not_one_of",
                "greater_than",
                "less_than",
                "is_missing",
            )
            if found.takes(c)
        ]
        out.append(
            CatalogueFieldOut(
                key=found.key,
                label=found.label,
                kind=found.kind,
                subjects=list(found.subjects),
                lines=list(found.lines),
                choices=list(found.choices),
                comparisons=comparisons,
                added=found.key in vocab.added,
                active=vocab.is_active(found.key),
                description=found.description,
            )
        )
    return CatalogueOut(
        fields=out,
        industry_types=[
            IndustryTypeOut.model_validate(i) for i in (vocab.industries or {}).values()
        ],
        endorsements=sorted(vocab.endorsements, key=lambda c: (len(c), c)),
    )


def fields(db: Session, user: User) -> list[CustomFieldOut]:
    """The organisation's added fields, by status and label."""
    found = db.scalars(
        select(CustomField)
        .where(CustomField.organisation_id == user.organisation_id)
        .order_by(CustomField.status, CustomField.label)
    )
    return [CustomFieldOut.model_validate(f) for f in found]
