"""The CUO view's routes: versions of the rules, their rules and notes, a
rule by hand, submitting and approving, added fields (contract section 3, P16, P17).

Reading needs `config:read`; changing a draft, loading a file, submitting and the added
fields need `config:edit`; approving and returning need `config:approve`.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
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
    FlagColour,
    Line,
    RuleOutcome,
    RuleSubject,
)
from app.models import (
    ConfigVersion,
    CustomField,
    GuideNote,
    Rule,
    User,
)
from app.routers.common import no_store
from app.rules import added_fields, shapes, versions
from app.rules.check import RuleRefused
from app.rules.loader import LoadRefused, load_rules_file
from app.rules.vocabulary import vocabulary
from app.schemas import (
    ApprovalDecisionIn,
    CustomFieldIn,
    CustomFieldOut,
    NoteOut,
    RuleIn,
    SubmitVersionIn,
)

router = APIRouter(prefix="/config", tags=["config"], dependencies=[Depends(no_store)])

Reader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
Editor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]
Approver = Annotated[User, Depends(require(Permission.CONFIG_APPROVE))]

MAX_FILE_BYTES = 10 * 1024 * 1024


# -- what these routes take ------------------------------------------------------------


class DecisionIn(BaseModel):
    decision: Literal["confirmed", "rejected", "undecided"]


class NoteDecisionIn(DecisionIn):
    # A "look for" of a playbook: the colour of the flag it raises (depth contract T13).
    colour: FlagColour | None = None


class DecideAllIn(BaseModel):
    decision: Literal["confirmed", "rejected"]


class CustomFieldChangeIn(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    choices: list[str] = []
    activate: bool = False


# -- helpers ----------------------------------------------------------------------------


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


def _refused(exc: RuleRefused) -> HTTPException:
    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "The rule cannot be taken: " + "; ".join(exc.reasons) + ".",
    )


def _conflict(exc: Exception) -> HTTPException:
    reasons = getattr(exc, "reasons", None)
    message = "Not now: " + "; ".join(reasons) + "." if reasons else str(exc)
    return HTTPException(status.HTTP_409_CONFLICT, message)


# -- the view and its versions ---------------------------------------------------------


@router.get("")
def overview(db: DbSession, user: Reader) -> shapes.ConfigOverview:
    """The titles the view is headed with, and how many versions wait for approval."""
    return shapes.overview(db, user)


@router.get("/versions")
def list_versions(
    db: DbSession, user: Reader, kind: ConfigKind | None = None
) -> list[shapes.VersionDetail]:
    """Every version, newest first, with its counts."""
    return shapes.version_details(db, user, kind)


@router.post("/versions/load", status_code=status.HTTP_201_CREATED)
async def load_version(
    db: DbSession,
    user: Editor,
    file: Annotated[UploadFile, File()],
    kind: Annotated[ConfigKind, Form()] = ConfigKind.APPETITE_RULES,
) -> shapes.VersionDetail:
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
    return shapes.version_detail(db, version)


@router.get("/versions/{version_id}")
def get_version(db: DbSession, user: Reader, version_id: uuid.UUID) -> shapes.VersionDetail:
    return shapes.version_detail(db, _version(db, user, version_id))


@router.get("/versions/{version_id}/mapping")
def get_mapping(db: DbSession, user: Reader, version_id: uuid.UUID) -> shapes.MappingOut:
    """An appetite version's industry types and SIC codes."""
    return shapes.mapping(db, _version(db, user, version_id))


@router.post("/versions/{version_id}/discard")
def discard_version(db: DbSession, user: Editor, version_id: uuid.UUID) -> shapes.VersionDetail:
    version = _version(db, user, version_id)
    try:
        versions.discard(db, user, version)
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return shapes.version_detail(db, version)


# -- rules -----------------------------------------------------------------------------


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
) -> shapes.RulePage:
    """A version's rules: search, filters, sorting and pages, each worded by code. For
    the current version, how many submissions each fired on."""
    return shapes.rule_page(
        db,
        user,
        _version(db, user, version_id),
        q=q,
        rule_set=rule_set,
        outcome=outcome,
        line=line,
        decision=decision,
        sort=sort,
        order=order,
        page=page,
        page_size=page_size,
    )


@router.post("/versions/{version_id}/rules", status_code=status.HTTP_201_CREATED)
def add_rule(db: DbSession, user: Editor, version_id: uuid.UUID, body: RuleIn) -> shapes.RuleRow:
    """Add a rule by hand to a draft. It is checked like a loaded rule, and undecided."""
    version = _version(db, user, version_id)
    try:
        rule = versions.add_rule(db, user, version, versions.spec_from(body), body.passage_id)
    except RuleRefused as exc:
        raise _refused(exc) from None
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return shapes.rule_row(db, vocabulary(db, user.organisation_id, version), rule)


@router.put("/rules/{rule_id}")
def edit_rule(db: DbSession, user: Editor, rule_id: uuid.UUID, body: RuleIn) -> shapes.RuleRow:
    rule = _rule(db, user, rule_id)
    try:
        versions.edit_rule(db, user, rule, versions.spec_from(body), body.passage_id)
    except RuleRefused as exc:
        raise _refused(exc) from None
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    version = db.get_one(ConfigVersion, rule.version_id)
    db.commit()  # before answering, so the next read sees it
    return shapes.rule_row(db, vocabulary(db, user.organisation_id, version), rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_rule(db: DbSession, user: Editor, rule_id: uuid.UUID) -> None:
    rule = _rule(db, user, rule_id)
    try:
        versions.remove_rule(db, user, rule)
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it


@router.post("/rules/{rule_id}/decision")
def decide_rule(
    db: DbSession, user: Editor, rule_id: uuid.UUID, body: DecisionIn
) -> shapes.RuleRow:
    """Confirm or reject one rule of a draft (or make it undecided again)."""
    rule = _rule(db, user, rule_id)
    try:
        versions.decide_rule(db, user, rule, Decision(body.decision))
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    except RuleRefused as exc:
        raise _refused(exc) from None
    version = db.get_one(ConfigVersion, rule.version_id)
    db.commit()  # before answering, so the next read sees it
    return shapes.rule_row(db, vocabulary(db, user.organisation_id, version), rule)


@router.post("/versions/{version_id}/decide-all")
def decide_all(
    db: DbSession, user: Editor, version_id: uuid.UUID, body: DecideAllIn
) -> shapes.VersionDetail:
    """Confirm or reject every undecided rule and note of a draft at once."""
    version = _version(db, user, version_id)
    try:
        versions.decide_all(db, user, version, Decision(body.decision))
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return shapes.version_detail(db, version)


@router.get("/versions/{version_id}/notes")
def list_notes(db: DbSession, user: Reader, version_id: uuid.UUID) -> list[NoteOut]:
    return shapes.notes(db, _version(db, user, version_id))


@router.post("/notes/{note_id}/decision")
def decide_note(db: DbSession, user: Editor, note_id: uuid.UUID, body: NoteDecisionIn) -> NoteOut:
    note: GuideNote = _owned(db, user, GuideNote, note_id, "note")
    try:
        versions.decide_note(db, user, note, Decision(body.decision), body.colour)
    except versions.NotADraft as exc:
        raise _conflict(exc) from None
    except versions.NotALookFor as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.commit()  # before answering, so the next read sees it
    return NoteOut.model_validate(note)


@router.get("/catalogue")
def get_catalogue(
    db: DbSession,
    user: Reader,
    version_id: uuid.UUID | None = None,
    applies_to: RuleSubject | None = None,
    line: Line | None = None,
) -> shapes.CatalogueOut:
    """The fields a rule may test, with the comparisons each takes and its choices, for
    the rule form; with a version, also that draft's proposed fields. Given what a rule
    applies to (and its line), only the fields such a rule may test."""
    version = _version(db, user, version_id) if version_id else None
    return shapes.catalogue(db, user, version, applies_to, line)


# -- submitting and approving ------------------------------------------------------------


@router.post("/versions/{version_id}/submit")
def submit_version(
    db: DbSession, user: Editor, version_id: uuid.UUID, body: SubmitVersionIn
) -> shapes.VersionDetail:
    """Send a draft for approval. Refused while anything in it is undecided."""
    version = _version(db, user, version_id)
    try:
        approval.submit(db, user, version, body.note)
    except approval.ApprovalRefused as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return shapes.version_detail(db, version)


@router.post("/versions/{version_id}/approve")
def approve_version(
    db: DbSession, user: Approver, version_id: uuid.UUID, body: ApprovalDecisionIn
) -> shapes.VersionDetail:
    """Approve a submitted version: it becomes current. Not your own submission."""
    version = _version(db, user, version_id)
    try:
        approval.approve(db, user, version, body.comment, expected_round=body.round)
    except approval.ApprovalRefused as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return shapes.version_detail(db, version)


@router.post("/versions/{version_id}/return")
def return_version(
    db: DbSession, user: Approver, version_id: uuid.UUID, body: ApprovalDecisionIn
) -> shapes.VersionDetail:
    """Return a submitted version with a comment: it is a draft again."""
    version = _version(db, user, version_id)
    try:
        approval.return_version(db, user, version, body.comment, expected_round=body.round)
    except approval.ApprovalRefused as exc:
        raise _conflict(exc) from None
    db.commit()  # before answering, so the next read sees it
    return shapes.version_detail(db, version)


@router.get("/approvals")
def list_waiting(db: DbSession, user: Approver) -> list[shapes.VersionDetail]:
    """What waits for approval, oldest first (contract section 3: `config:approve`). The
    owner sees a version's status in the view itself."""
    return [shapes.version_detail(db, v) for v in approval.waiting(db, user.organisation_id)]


# -- added fields --------------------------------------------------------------------------


@router.get("/fields")
def list_fields(db: DbSession, user: Reader) -> list[CustomFieldOut]:
    return shapes.fields(db, user)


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
