"""What a rule of one version may say: the catalogue's fields, the fields the CUO added,
the version's industry types and the endorsement catalogue (contract 4.4 and 5).

The loader, the rule form, the evaluator and the plain wording all read rules through a
`Vocabulary`, so a rule is checked and worded against the same words it is run with.
A draft also sees the fields proposed in it; only active fields are ever evaluated.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.enums import ConfigKind, CustomFieldScope, CustomFieldStatus, CustomFieldType, Line
from app.enums import RuleSubject as S
from app.models import ConfigVersion, CustomField, Endorsement, IndustryType
from app.rules import catalogue
from app.rules.catalogue import ALL_LINES, CatalogueField, FieldKind
from app.rules.industry import current_appetite_version

# How an added field's type reads as a catalogue field's kind.
ADDED_KINDS: dict[CustomFieldType, FieldKind] = {
    CustomFieldType.TEXT: "text",
    CustomFieldType.NUMBER: "number",
    CustomFieldType.MONEY: "money",
    CustomFieldType.YES_NO: "yes_no",
    CustomFieldType.DATE: "date",
    CustomFieldType.CHOICE: "choice",
}

ADDED_PREFIX = "custom."


def added_key(key: str) -> str:
    """The name a rule's condition uses for an added field: ``custom.<key>``."""
    return f"{ADDED_PREFIX}{key}"


def added_field(definition: CustomField) -> CatalogueField:
    """An added field as the catalogue would declare it."""
    on_a_line = definition.scope == CustomFieldScope.LINE
    return CatalogueField(
        added_key(definition.key),
        definition.label,
        ADDED_KINDS[CustomFieldType(definition.type)],
        (S.LINE,) if on_a_line else (S.SUBMISSION,),
        lines=(Line(definition.line),) if on_a_line and definition.line else ALL_LINES,
        choices=tuple(definition.choices or ()),
        description="A field the configuration owner added",
    )


def fits(found: CatalogueField, subject: S, line: Line | None) -> bool:
    """Whether a rule on `subject` (about `line`) may test `found` (contract 4.4)."""
    if subject in found.subjects:
        if subject != S.LINE:
            return True
        # A rule on every requested line may test only what every line has.
        if line is None:
            return set(found.lines) == set(Line)
        return line in found.lines
    # Any record's rule may also test the submission's fields.
    return S.SUBMISSION in found.subjects


@dataclass
class Vocabulary:
    fields: dict[str, CatalogueField]
    # Added fields by condition name, and whether each may be evaluated (active).
    added: dict[str, CustomField] = field(default_factory=dict)
    # The industry types rules may name, by key; None when no appetite version is known.
    industries: dict[str, IndustryType] | None = None
    endorsements: dict[str, Endorsement] = field(default_factory=dict)
    # The kind of the version the rules belong to, which words their outcomes.
    kind: ConfigKind | None = None

    def field(self, subject: S, key: str, line: Line | None = None) -> CatalogueField | None:
        found = self.fields.get(key)
        if found is None or not fits(found, subject, line):
            return None
        return found

    def segments(self) -> set[str]:
        return {i.segment for i in (self.industries or {}).values()}

    def is_active(self, key: str) -> bool:
        definition = self.added.get(key)
        return definition is None or definition.status == CustomFieldStatus.ACTIVE

    def industry_name(self, key: str) -> str | None:
        found = (self.industries or {}).get(key)
        return found.name if found else None

    def endorsement_by_id(self, endorsement_id: uuid.UUID | None) -> Endorsement | None:
        return next((e for e in self.endorsements.values() if e.id == endorsement_id), None)


def industry_version(db: Session, version: ConfigVersion) -> ConfigVersion | None:
    """The appetite version whose industry types a version's rules name: its own for an
    appetite version, else the current one."""
    if version.kind == ConfigKind.APPETITE_RULES:
        return version
    return current_appetite_version(db, version.organisation_id)


def vocabulary(
    db: Session, organisation_id: uuid.UUID, version: ConfigVersion | None = None
) -> Vocabulary:
    """The words rules of `version` may use. With no version: the current ones."""
    fields: dict[str, CatalogueField] = dict(catalogue.BY_KEY)
    shown = [CustomField.status == CustomFieldStatus.ACTIVE]
    if version is not None:
        shown.append(CustomField.proposed_in_version_id == version.id)
    definitions = db.scalars(
        select(CustomField).where(CustomField.organisation_id == organisation_id, or_(*shown))
    ).all()
    added: dict[str, CustomField] = {}
    for definition in definitions:
        if definition.status == CustomFieldStatus.RETIRED:
            continue
        key = added_key(definition.key)
        fields[key] = added_field(definition)
        added[key] = definition

    appetite = (
        industry_version(db, version)
        if version is not None
        else current_appetite_version(db, organisation_id)
    )
    industries = None
    if appetite is not None:
        industries = {
            i.key: i
            for i in db.scalars(
                select(IndustryType)
                .where(IndustryType.version_id == appetite.id)
                .order_by(IndustryType.segment, IndustryType.name)
            )
        }
    endorsements = {
        e.code: e
        for e in db.scalars(
            select(Endorsement).where(Endorsement.organisation_id == organisation_id)
        )
    }
    return Vocabulary(
        fields,
        added,
        industries,
        endorsements,
        ConfigKind(version.kind) if version is not None else None,
    )
