"""The CUO view's routes (`m2b-rules`): versions of the rules, their rules and notes, a
rule by hand, submitting and approving, added fields (contract section 3, P16, P17).

Reading needs `config:read`; changing a draft, loading a file, submitting and the added
fields need `config:edit`; approving and returning need `config:approve`.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import approval
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import (
    ConfigKind,
    CustomFieldStatus,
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
from app.rules import added_fields, versions
from app.rules.check import RuleRefused
from app.rules.loader import LoadRefused, load_rules_file
from app.rules.vocabulary import Vocabulary, vocabulary
from app.rules.wording import word_rule
from app.schemas import (
    ApprovalDecisionIn,
    ApprovalOut,
    CustomFieldIn,
    CustomFieldOut,
    IndustryTypeOut,
    NoteOut,
    RuleIn,
    RuleOut,
    SicMappingOut,
    SubmitVersionIn,
    UserSummary,
    VersionOut,
)


def _not_cached(response: Response) -> None:
    """A version changes under the same address (submitted, approved, a rule added), so
    no answer may be kept by the browser or anything between: re-reading it after a
    change must reach the API."""
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/config", tags=["config"], dependencies=[Depends(_not_cached)])

Reader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
Editor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]
Approver = Annotated[User, Depends(require(Permission.CONFIG_APPROVE))]

MAX_FILE_BYTES = 10 * 1024 * 1024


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


class DecisionIn(BaseModel):
    decision: Literal["confirmed", "rejected", "undecided"]


class DecideAllIn(BaseModel):
    decision: Literal["confirmed", "rejected"]


class CustomFieldChangeIn(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    choices: list[str] = []
    activate: bool = False


class MappingOut(BaseModel):
    industry_types: list[IndustryTypeOut]
    sic_codes: list[SicMappingOut]


# -- helpers ----------------------------------------------------------------------------


def _summary(db: Session, user_id: uuid.UUID | None) -> UserSummary | None:
    if user_id is None:
        return None
    found = db.get(User, user_id)
    return UserSummary.model_validate(found) if found else None


def _owned(db: Session, user: User, model: Any, record_id: uuid.UUID, what: str) -> Any:
    """A record of the person's own organisation, or 404: the query is scoped first."""
    found = db.scalar(
        select(model).where(model.id == record_id, model.organisation_id == user.organisation_id)
    )
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No such {what}")
    return found


def _version(db: Session, user: User, version_id: uuid.UUID) -> ConfigVersion:
    found: ConfigVersion = _owned(db, user, ConfigVersion, version_id, "version")
    return found


def _rule(db: Session, user: User, rule_id: uuid.UUID) -> Rule:
    found: Rule = _owned(db, user, Rule, rule_id, "rule")
    return found


def _version_out(db: Session, version: ConfigVersion) -> VersionOut:
    rounds = db.scalars(
        select(Approval).where(Approval.version_id == version.id).order_by(Approval.round)
    ).all()
    return VersionOut(
        id=version.id,
        kind=version.kind,
        number=version.number,
        status=version.status,
        origin=version.origin,
        based_on_version_id=version.based_on_version_id,
        created_by=_summary(db, version.created_by_user_id),
        created_at=version.created_at,
        approved_at=version.approved_at,
        approvals=[
            ApprovalOut(
                id=a.id,
                round=a.round,
                submitted_by=_summary(db, a.submitted_by_user_id),
                submitted_at=a.submitted_at,
                submitter_note=a.submitter_note,
                decision=a.decision,
                decided_by=_summary(db, a.decided_by_user_id),
                decided_at=a.decided_at,
                comment=a.comment,
            )
            for a in rounds
        ],
    )


def _count(db: Session, model: Any, version: ConfigVersion) -> int:
    return len(db.scalars(select(model.id).where(model.version_id == version.id)).all())


def _detail(db: Session, version: ConfigVersion) -> VersionDetail:
    rules = db.scalars(select(Rule.decision).where(Rule.version_id == version.id)).all()
    is_rules = version.kind in versions.RULE_KINDS
    blockers: list[str] = []
    if version.status == VersionStatus.DRAFT:
        blockers = approval.READY[ConfigKind(version.kind)](db, version)
    return VersionDetail(
        **_version_out(db, version).model_dump(),
        rule_count=len(rules),
        undecided=sum(1 for d in rules if d == Decision.UNDECIDED),
        rejected=sum(1 for d in rules if d == Decision.REJECTED),
        note_count=_count(db, GuideNote, version) if is_rules else 0,
        sic_codes=_count(db, SicMapping, version),
        industry_types=_count(db, IndustryType, version),
        blockers=blockers,
    )


def _rule_out(db: Session, vocab: Vocabulary, rule: Rule, fired: int | None = None) -> RuleRow:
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
        decided_by=_summary(db, rule.decided_by_user_id),
        decided_at=rule.decided_at,
        wording=word_rule(vocab, rule),
        fired_on=fired,
    )


def _refused(exc: RuleRefused) -> HTTPException:
    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "The rule cannot be taken: " + "; ".join(exc.reasons) + ".",
    )


def _conflict(exc: Exception) -> HTTPException:
    reasons = getattr(exc, "reasons", None)
    message = "Not now: " + "; ".join(reasons) + "." if reasons else str(exc)
    return HTTPException(status.HTTP_409_CONFLICT, message)


def _title(db: Session, user: User, key: RoleKey) -> str:
    found = db.scalar(
        select(Role.name).where(Role.organisation_id == user.organisation_id, Role.key == key)
    )
    return found or key.value.replace("_", " ").capitalize()


# -- the view and its versions ---------------------------------------------------------


@router.get("")
def overview(db: DbSession, user: Reader) -> ConfigOverview:
    """The titles the view is headed with, and how many versions wait for approval."""
    return ConfigOverview(
        owner_title=_title(db, user, RoleKey.CONFIGURATION_OWNER),
        approver_title=_title(db, user, RoleKey.CONFIGURATION_APPROVER),
        waiting=len(approval.waiting(db, user.organisation_id)),
    )


@router.get("/versions")
def list_versions(
    db: DbSession, user: Reader, kind: ConfigKind | None = None
) -> list[VersionDetail]:
    """Every version, newest first, with its counts."""
    query = select(ConfigVersion).where(ConfigVersion.organisation_id == user.organisation_id)
    if kind is not None:
        query = query.where(ConfigVersion.kind == kind)
    found = db.scalars(query.order_by(ConfigVersion.kind, ConfigVersion.number.desc())).all()
    return [_detail(db, v) for v in found]


@router.post("/versions/load", status_code=status.HTTP_201_CREATED)
async def load_version(
    db: DbSession,
    user: Editor,
    file: Annotated[UploadFile, File()],
    kind: Annotated[ConfigKind, Form()] = ConfigKind.APPETITE_RULES,
) -> VersionDetail:
    """Load a rules file as a new draft version. Every bad row is named, and then
    nothing is loaded."""
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is larger than 10 MB")
    try:
        version = load_rules_file(db, user, kind, content, file.filename or "rules.xlsx")
    except LoadRefused as refused:
        # One problem a line, each with its sheet and row, for the person to fix.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "\n".join(
                [f"The file was not loaded. {len(refused.problems)} problems:"]
                + [str(p) for p in refused.problems]
            ),
        ) from None
    db.commit()  # before answering, so the next read sees it
    return _detail(db, version)


@router.get("/versions/{version_id}")
def get_version(db: DbSession, user: Reader, version_id: uuid.UUID) -> VersionDetail:
    return _detail(db, _version(db, user, version_id))


@router.get("/versions/{version_id}/mapping")
def get_mapping(db: DbSession, user: Reader, version_id: uuid.UUID) -> MappingOut:
    """An appetite version's industry types and SIC codes."""
    version = _version(db, user, version_id)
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


@router.post("/versions/{version_id}/discard")
def discard_version(db: DbSession, user: Editor, version_id: uuid.UUID) -> VersionDetail:
    version = _version(db, user, version_id)
    try:
        versions.discard(db, user, version)
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return _detail(db, version)


# -- rules -----------------------------------------------------------------------------

_SORTS = {"ordinal", "name", "rule_set", "line", "outcome", "points", "decision", "fired_on"}


@router.get("/versions/{version_id}/rules")
def list_rules(
    db: DbSession,
    user: Reader,
    version_id: uuid.UUID,
    q: str | None = None,
    rule_set: str | None = None,
    outcome: RuleOutcome | None = None,
    line: Line | None = None,
    decision: Decision | None = None,
    sort: str = "ordinal",
    order: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> RulePage:
    """A version's rules: search, filters, sorting and pages, each worded by code. For
    the current version, how many submissions each fired on."""
    version = _version(db, user, version_id)
    vocab = vocabulary(db, user.organisation_id, version)
    every = db.scalars(select(Rule).where(Rule.version_id == version.id)).all()
    counts = (
        versions.fired_counts(db, version) if version.status == VersionStatus.APPROVED else None
    )
    rows = [_rule_out(db, vocab, r, None if counts is None else counts.get(r.id, 0)) for r in every]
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


@router.post("/versions/{version_id}/rules", status_code=status.HTTP_201_CREATED)
def add_rule(db: DbSession, user: Editor, version_id: uuid.UUID, body: RuleIn) -> RuleRow:
    """Add a rule by hand to a draft. It is checked like a loaded rule, and undecided."""
    version = _version(db, user, version_id)
    try:
        rule = versions.add_rule(db, user, version, versions.spec_from(body), body.passage_id)
    except RuleRefused as exc:
        raise _refused(exc) from None
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return _rule_out(db, vocabulary(db, user.organisation_id, version), rule)


@router.put("/rules/{rule_id}")
def edit_rule(db: DbSession, user: Editor, rule_id: uuid.UUID, body: RuleIn) -> RuleRow:
    rule = _rule(db, user, rule_id)
    try:
        versions.edit_rule(db, user, rule, versions.spec_from(body), body.passage_id)
    except RuleRefused as exc:
        raise _refused(exc) from None
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    version = db.get_one(ConfigVersion, rule.version_id)
    db.commit()  # before answering, so the next read sees it
    return _rule_out(db, vocabulary(db, user.organisation_id, version), rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_rule(db: DbSession, user: Editor, rule_id: uuid.UUID) -> None:
    rule = _rule(db, user, rule_id)
    try:
        versions.remove_rule(db, user, rule)
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it


@router.post("/rules/{rule_id}/decision")
def decide_rule(db: DbSession, user: Editor, rule_id: uuid.UUID, body: DecisionIn) -> RuleRow:
    """Confirm or reject one rule of a draft (or make it undecided again)."""
    rule = _rule(db, user, rule_id)
    try:
        versions.decide_rule(db, user, rule, Decision(body.decision))
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    version = db.get_one(ConfigVersion, rule.version_id)
    db.commit()  # before answering, so the next read sees it
    return _rule_out(db, vocabulary(db, user.organisation_id, version), rule)


@router.post("/versions/{version_id}/decide-all")
def decide_all(
    db: DbSession, user: Editor, version_id: uuid.UUID, body: DecideAllIn
) -> VersionDetail:
    """Confirm or reject every undecided rule and note of a draft at once."""
    version = _version(db, user, version_id)
    try:
        versions.decide_all(db, user, version, Decision(body.decision))
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return _detail(db, version)


@router.get("/versions/{version_id}/notes")
def list_notes(db: DbSession, user: Reader, version_id: uuid.UUID) -> list[NoteOut]:
    version = _version(db, user, version_id)
    return [
        NoteOut.model_validate(n)
        for n in db.scalars(
            select(GuideNote)
            .where(GuideNote.version_id == version.id)
            .order_by(GuideNote.created_at)
        )
    ]


@router.post("/notes/{note_id}/decision")
def decide_note(db: DbSession, user: Editor, note_id: uuid.UUID, body: DecisionIn) -> NoteOut:
    note: GuideNote = _owned(db, user, GuideNote, note_id, "note")
    try:
        versions.decide_note(db, user, note, Decision(body.decision))
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return NoteOut.model_validate(note)


@router.get("/catalogue")
def get_catalogue(
    db: DbSession,
    user: Reader,
    version_id: uuid.UUID | None = None,
    applies_to: RuleSubject | None = None,
    line: Line | None = None,
) -> CatalogueOut:
    """The fields a rule may test, with the comparisons each takes and its choices, for
    the rule form; with a version, also that draft's proposed fields. Given what a rule
    applies to (and its line), only the fields such a rule may test."""
    version = _version(db, user, version_id) if version_id else None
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


# -- submitting and approving ------------------------------------------------------------


@router.post("/versions/{version_id}/submit")
def submit_version(
    db: DbSession, user: Editor, version_id: uuid.UUID, body: SubmitVersionIn
) -> VersionDetail:
    """Send a draft for approval. Refused while anything in it is undecided."""
    version = _version(db, user, version_id)
    try:
        approval.submit(db, user, version, body.note)
    except approval.ApprovalRefused as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return _detail(db, version)


@router.post("/versions/{version_id}/approve")
def approve_version(
    db: DbSession, user: Approver, version_id: uuid.UUID, body: ApprovalDecisionIn
) -> VersionDetail:
    """Approve a submitted version: it becomes current. Not your own submission."""
    version = _version(db, user, version_id)
    try:
        approval.approve(db, user, version, body.comment)
    except approval.ApprovalRefused as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return _detail(db, version)


@router.post("/versions/{version_id}/return")
def return_version(
    db: DbSession, user: Approver, version_id: uuid.UUID, body: ApprovalDecisionIn
) -> VersionDetail:
    """Return a submitted version with a comment: it is a draft again."""
    version = _version(db, user, version_id)
    try:
        approval.return_version(db, user, version, body.comment)
    except approval.ApprovalRefused as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return _detail(db, version)


@router.get("/approvals")
def list_waiting(db: DbSession, user: Approver) -> list[VersionDetail]:
    """What waits for approval, oldest first (contract section 3: `config:approve`). The
    owner sees a version's status in the view itself."""
    return [_detail(db, v) for v in approval.waiting(db, user.organisation_id)]


# -- added fields --------------------------------------------------------------------------


@router.get("/fields")
def list_fields(db: DbSession, user: Reader) -> list[CustomFieldOut]:
    found = db.scalars(
        select(CustomField)
        .where(CustomField.organisation_id == user.organisation_id)
        .order_by(CustomField.status, CustomField.label)
    )
    return [CustomFieldOut.model_validate(f) for f in found]


@router.post("/fields", status_code=status.HTTP_201_CREATED)
def add_field(db: DbSession, user: Editor, body: CustomFieldIn) -> CustomFieldOut:
    """Add a field rules can test. Active at once; logged without approval."""
    try:
        field = added_fields.add(
            db,
            user,
            key=body.key,
            label=body.label,
            type_=body.type,
            choices=body.choices,
            scope=body.scope,
            line=body.line,
        )
    except added_fields.FieldRefused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return CustomFieldOut.model_validate(field)


def _field(db: Session, user: User, field_id: uuid.UUID) -> CustomField:
    found: CustomField = _owned(db, user, CustomField, field_id, "field")
    db.commit()  # before answering, so the next read sees it
    return found


@router.put("/fields/{field_id}")
def change_field(
    db: DbSession, user: Editor, field_id: uuid.UUID, body: CustomFieldChangeIn
) -> CustomFieldOut:
    field = _field(db, user, field_id)
    try:
        added_fields.change(
            db, user, field, label=body.label, choices=body.choices, activate=body.activate
        )
    except added_fields.FieldRefused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.commit()  # before answering, so the next read sees it
    return CustomFieldOut.model_validate(field)


@router.post("/fields/{field_id}/retire")
def retire_field(db: DbSession, user: Editor, field_id: uuid.UUID) -> CustomFieldOut:
    field = _field(db, user, field_id)
    if field.status == CustomFieldStatus.RETIRED:
        return CustomFieldOut.model_validate(field)
    try:
        added_fields.retire(db, user, field)
    except added_fields.FieldRefused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.commit()  # before answering, so the next read sees it
    return CustomFieldOut.model_validate(field)
