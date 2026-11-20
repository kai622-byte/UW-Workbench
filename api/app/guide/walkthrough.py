"""The walk-through of an uploaded guide's draft: its passages in the file's order,
grouped as the file groups them (a row of a table, or the text under a heading), each
with the rules and notes drafted from it, and what changed since the base version.

Rules are worded by `app.rules.wording`, from the rule itself, never by a model.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import (
    ConfigKind,
    CustomFieldStatus,
    Decision,
    GuideNoteKind,
    MessageAuthor,
    PassageDisposition,
    RuleOrigin,
)
from app.guide import changes, chat, passages
from app.guide.upload import DraftingState, state
from app.models import (
    ConfigVersion,
    CustomField,
    Endorsement,
    GuideDocument,
    GuideNote,
    GuidePassage,
    Rule,
    SicMapping,
    User,
)
from app.rules.vocabulary import Vocabulary, added_key, vocabulary
from app.rules.wording import word_rule
from app.schemas import (
    CustomFieldOut,
    GuideDocumentOut,
    MessageOut,
    NoteOut,
    PassageOut,
    RuleOut,
    UserSummary,
)

Change = Literal["new", "changed", "carried", "kept", "manual", "clarified"]
NO_PASSAGE = "Not tied to a passage"
GONE = "No longer in the guide"


class RuleStep(RuleOut):
    change: Change
    # The rule it replaces (the base version's, or one a reply proposes to replace).
    was: str | None = None
    # Fields proposed in this draft that it tests, still to confirm with it.
    proposes: list[str] = Field(default_factory=list)


class NoteStep(NoteOut):
    # A note, or in a playbook a "look for": what a model reads the documents for (D4).
    kind: GuideNoteKind = GuideNoteKind.NOTE
    by_model: bool
    created_at: datetime


class PassageStep(PassageOut):
    column: str | None = None
    # The assistant asked about it in the conversation.
    asked: bool = False
    rules: list[RuleStep] = Field(default_factory=list)
    notes: list[NoteStep] = Field(default_factory=list)


class RemovedRule(BaseModel):
    rule_id: uuid.UUID
    name: str
    wording: str


class Step(BaseModel):
    title: str
    layout: Literal["row", "text"]
    # Something here is new, changed, removed or still to decide.
    changed: bool
    # Rules and notes undecided, and passages neither covered nor marked.
    open: int
    passages: list[PassageStep]
    removed: list[RemovedRule] = Field(default_factory=list)
    # Rules and notes not tied to any passage of this step.
    rules: list[RuleStep] = Field(default_factory=list)
    notes: list[NoteStep] = Field(default_factory=list)


class CodeChangeOut(BaseModel):
    sic_code: str
    change: Literal["new", "changed", "removed"]
    description: str | None
    was: str | None
    now: str | None


class DraftingOut(BaseModel):
    state: Literal["not_started", "running", "drafted", "failed"]
    at: datetime | None
    message: str | None
    model: str | None
    prompt_version: str | None
    counts: dict[str, int] | None
    problems: list[str] | None


class Counts(BaseModel):
    passages: int = 0
    uncovered: int = 0
    no_rule_needed: int = 0
    rules: int = 0
    undecided: int = 0
    new: int = 0
    changed: int = 0
    carried: int = 0
    removed: int = 0
    notes: int = 0
    look_fors: int = 0


class ProposedFieldOut(CustomFieldOut):
    # The rules of this draft that test it.
    rules: int = 0


class ChatOut(BaseModel):
    state: Literal["idle", "asking", "replying", "failed"]
    failure: str | None
    failed: Literal["ask", "reply"] | None
    messages: list[MessageOut]


class GuideOut(BaseModel):
    version_id: uuid.UUID
    kind: ConfigKind = ConfigKind.APPETITE_RULES
    document: GuideDocumentOut | None
    uploaded_by: UserSummary | None
    drafting: DraftingOut
    based_on_number: int | None
    steps: list[Step]
    mapping_changes: list[CodeChangeOut]
    sic_codes: int
    counts: Counts
    proposed_fields: list[ProposedFieldOut] = Field(default_factory=list)


def _change(rule: Rule) -> Change:
    if rule.origin == RuleOrigin.CARRIED:
        # Kept by the CUO after the new guide dropped it, or carried as drafted.
        return "kept" if (rule.drafting or {}).get("change") == "kept" else "carried"
    if rule.origin == RuleOrigin.DRAFTED:
        said = (rule.drafting or {}).get("change")
        return "changed" if said == "changed" else "new"
    if rule.origin == RuleOrigin.CLARIFIED:
        return "clarified"
    return "manual"


def _rule_step(
    db: Session,
    vocab: Vocabulary,
    rule: Rule,
    was: dict[uuid.UUID, str],
    users: dict[uuid.UUID, UserSummary],
    proposed: dict[str, CustomField] | None = None,
) -> RuleStep:
    endorsement = db.get(Endorsement, rule.endorsement_id) if rule.endorsement_id else None
    was_id = (rule.drafting or {}).get("was_rule_id") or (rule.drafting or {}).get("replaces")
    change = _change(rule)
    return RuleStep(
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
        decided_by=users.get(rule.decided_by_user_id) if rule.decided_by_user_id else None,
        decided_at=rule.decided_at,
        wording=word_rule(vocab, rule),
        change=change,
        was=was.get(uuid.UUID(was_id)) if was_id and change in ("changed", "clarified") else None,
        proposes=[
            proposed[c["field"]].label
            for c in rule.conditions or []
            if proposed and c.get("field") in proposed
        ],
    )


def _note_step(note: GuideNote) -> NoteStep:
    return NoteStep(
        id=note.id,
        passage_id=note.passage_id,
        text=note.text,
        kind=note.kind,
        origin=note.origin,
        decision=note.decision,
        # Drafted, clarified or carried here: every note of an uploaded guide's draft that
        # a person did not write came back from the model.
        by_model=note.origin in (RuleOrigin.DRAFTED, RuleOrigin.CLARIFIED, RuleOrigin.CARRIED),
        created_at=note.created_at,
    )


def _open_rule(rule: RuleStep | NoteStep) -> bool:
    return rule.decision == Decision.UNDECIDED


def build(db: Session, version: ConfigVersion) -> GuideOut:
    document = db.scalar(
        select(GuideDocument).where(
            GuideDocument.organisation_id == version.organisation_id,
            GuideDocument.version_id == version.id,
        )
    )
    vocab = vocabulary(db, version.organisation_id, version)
    base = (
        db.scalar(
            select(ConfigVersion).where(
                ConfigVersion.id == version.based_on_version_id,
                ConfigVersion.organisation_id == version.organisation_id,
            )
        )
        if version.based_on_version_id
        else None
    )
    base_vocab = vocabulary(db, version.organisation_id, base) if base else vocab

    rows = db.scalars(
        select(GuidePassage)
        .where(
            GuidePassage.organisation_id == version.organisation_id,
            GuidePassage.version_id == version.id,
        )
        .order_by(GuidePassage.ordinal)
    ).all()
    rules = db.scalars(
        select(Rule)
        .where(Rule.organisation_id == version.organisation_id, Rule.version_id == version.id)
        .order_by(Rule.ordinal)
    ).all()
    notes = db.scalars(
        select(GuideNote)
        .where(
            GuideNote.organisation_id == version.organisation_id, GuideNote.version_id == version.id
        )
        .order_by(GuideNote.created_at)
    ).all()
    users = {
        u.id: UserSummary.model_validate(u)
        for u in db.scalars(
            select(User).where(
                User.organisation_id == version.organisation_id,
                User.id.in_(
                    {r.decided_by_user_id for r in rules if r.decided_by_user_id}
                    | (
                        {document.uploaded_by_user_id}
                        if document and document.uploaded_by_user_id
                        else set()
                    )
                ),
            )
        )
    }
    was_ids = {
        uuid.UUID(r.drafting.get("was_rule_id") or r.drafting["replaces"])
        for r in rules
        if r.drafting and (r.drafting.get("was_rule_id") or r.drafting.get("replaces"))
    }
    was = (
        {
            r.id: word_rule(base_vocab, r)
            for r in db.scalars(
                select(Rule).where(
                    Rule.organisation_id == version.organisation_id, Rule.id.in_(was_ids)
                )
            )
        }
        if was_ids
        else {}
    )

    fields = chat.proposed_fields(db, version)
    still_proposed = {added_key(f.key): f for f in fields if f.status == CustomFieldStatus.PROPOSED}
    asked = {
        p
        for m in chat.messages(db, version)
        if m.author == MessageAuthor.MODEL and m.prompt_version == chat.ask_version(version)
        for p in m.passage_ids
    }
    rule_steps = [_rule_step(db, vocab, r, was, users, still_proposed) for r in rules]
    note_steps = [_note_step(n) for n in notes]
    by_passage_rules: dict[uuid.UUID | None, list[RuleStep]] = {}
    for rule_step in rule_steps:
        by_passage_rules.setdefault(rule_step.passage_id, []).append(rule_step)
    by_passage_notes: dict[uuid.UUID | None, list[NoteStep]] = {}
    for note in note_steps:
        by_passage_notes.setdefault(note.passage_id, []).append(note)

    steps: dict[str, Step] = {}
    at_locator: dict[str, str] = {}
    counts = Counts(passages=len(rows))
    for row in rows:
        own_rules = by_passage_rules.get(row.id, [])
        own_notes = by_passage_notes.get(row.id, [])
        covered: Literal["rule", "note", "none"] = (
            "rule"
            if any(r.decision != Decision.REJECTED for r in own_rules)
            else "note"
            if any(n.decision != Decision.REJECTED for n in own_notes)
            else "none"
        )
        if covered == "none":
            if row.disposition == PassageDisposition.NO_RULE_NEEDED:
                counts.no_rule_needed += 1
            else:
                counts.uncovered += 1
        title = passages.group_of(row.kind, row.context) or (row.locator or "The guide")
        if row.locator and row.kind == "table_cell":
            at_locator.setdefault(row.locator, title)
        step = steps.setdefault(
            title,
            Step(
                title=title,
                layout="row" if row.kind == "table_cell" else "text",
                changed=False,
                open=0,
                passages=[],
            ),
        )
        step.passages.append(
            PassageStep(
                id=row.id,
                document_id=row.document_id,
                ordinal=row.ordinal,
                kind=row.kind,
                page=row.page,
                locator=row.locator,
                text=row.text,
                context=row.context,
                disposition=row.disposition,
                covered_by=covered,
                column=passages.column_of(row.kind, row.context),
                asked=str(row.id) in asked,
                rules=own_rules,
                notes=own_notes,
            )
        )
        uncovered = covered == "none" and row.disposition == PassageDisposition.UNDECIDED
        items: list[RuleStep | NoteStep] = [*own_rules, *own_notes]
        step.open += int(uncovered) + sum(1 for x in items if _open_rule(x))
        # A step stays in the walk-through once the CUO has acted in it, so it does not
        # move away while they work through it.
        if (
            covered == "none"
            or any(isinstance(x, RuleStep) and x.change != "carried" for x in items)
            or any(isinstance(x, NoteStep) and x.origin != RuleOrigin.CARRIED for x in items)
            or any(_open_rule(x) for x in items)
        ):
            step.changed = True

    loose_rules = by_passage_rules.get(None, [])
    loose_notes = by_passage_notes.get(None, [])
    if loose_rules or loose_notes:
        step = steps.setdefault(
            NO_PASSAGE, Step(title=NO_PASSAGE, layout="text", changed=True, open=0, passages=[])
        )
        step.rules, step.notes = loose_rules, loose_notes
        step.open += sum(1 for r in loose_rules if _open_rule(r)) + sum(
            1 for n in loose_notes if _open_rule(n)
        )

    # The base version's rules the draft has nothing for, under the group they came from.
    drafting: DraftingState = state(db, version)
    # Until the rules are drafted, nothing has been dropped: they are not there yet.
    gone = changes.removed(db, version) if drafting.state == "drafted" else []
    if gone:
        old_passages = {
            p.id: p
            for p in db.scalars(
                select(GuidePassage).where(
                    GuidePassage.organisation_id == version.organisation_id,
                    GuidePassage.id.in_({r.passage_id for r in gone if r.passage_id}),
                )
            )
        }
        for rule in gone:
            old = old_passages.get(rule.passage_id) if rule.passage_id else None
            # The step of the passage now at the same place, else the group it was in.
            title = ""
            if old is not None:
                title = at_locator.get(old.locator or "") or passages.group_of(
                    old.kind, old.context
                )
            found = steps.get(title) if title else None
            step = found or steps.setdefault(
                GONE, Step(title=GONE, layout="text", changed=True, open=0, passages=[])
            )
            step.removed.append(
                RemovedRule(rule_id=rule.id, name=rule.name, wording=word_rule(base_vocab, rule))
            )
            step.changed = True

    counts.rules = len(rule_steps)
    counts.undecided = sum(1 for r in rule_steps if _open_rule(r)) + sum(
        1 for n in note_steps if _open_rule(n)
    )
    counts.new = sum(1 for r in rule_steps if r.change in ("new", "manual", "clarified"))
    counts.changed = sum(1 for r in rule_steps if r.change == "changed")
    counts.carried = sum(1 for r in rule_steps if r.change in ("carried", "kept"))
    counts.removed = len(gone)
    counts.look_fors = sum(1 for n in note_steps if n.kind == GuideNoteKind.LOOK_FOR)
    counts.notes = len(note_steps) - counts.look_fors

    return GuideOut(
        version_id=version.id,
        kind=ConfigKind(version.kind),
        document=GuideDocumentOut.model_validate(document) if document else None,
        uploaded_by=users.get(document.uploaded_by_user_id)
        if document and document.uploaded_by_user_id
        else None,
        drafting=DraftingOut(**drafting.__dict__),
        based_on_number=base.number if base else None,
        steps=list(steps.values()),
        mapping_changes=[
            CodeChangeOut(**c.__dict__)
            for c in (changes.mapping_changes(db, version) if drafting.state == "drafted" else [])
        ],
        sic_codes=len(
            db.scalars(
                select(SicMapping.id).where(
                    SicMapping.organisation_id == version.organisation_id,
                    SicMapping.version_id == version.id,
                )
            ).all()
        ),
        counts=counts,
        proposed_fields=[
            ProposedFieldOut(
                **CustomFieldOut.model_validate(f).model_dump(),
                rules=sum(
                    1
                    for r in rules
                    if any(c.get("field") == added_key(f.key) for c in r.conditions or [])
                ),
            )
            for f in fields
        ],
    )
