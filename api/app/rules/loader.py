"""The rules file: an Excel workbook the CUO can read and write (contract section 5).

Sheet `Rules`: one row per rule with its name, set, passage, what it applies to, the
line it is about, up to four conditions (field, comparison, value), the outcome, the
endorsement for a recommendation, and the message; no rule takes points (depth contract
T2, T12). For an appetite version also sheet `Industry types` (SIC code, description,
industry type, name, segment) and sheet `Notes` (passage, text); for a playbook sheet
`Notes` and sheet `Look for` (passage, text, and the colour of the flag it raises, red
when empty).

Loading makes a draft version whose rules and notes are undecided. Every row is checked
first, with the same check as the rule form; a row that names an unknown field, a
comparison the field's type does not take, or a value of the wrong type is refused with
its row and the reason, and then nothing is loaded.
"""

from __future__ import annotations

import io
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity
from app.enums import (
    ConfigKind,
    Decision,
    FlagColour,
    GuideNoteKind,
    PassageDisposition,
    PassageKind,
    RuleOrigin,
    VersionOrigin,
    VersionStatus,
)
from app.models import (
    ConfigVersion,
    Endorsement,
    GuideNote,
    GuidePassage,
    IndustryType,
    Rule,
    SicMapping,
    User,
)
from app.rules.check import CheckedRule, RuleRefused, RuleSpec, check_rule
from app.rules.vocabulary import vocabulary

MAX_CONDITIONS = 4
_CELL = re.compile(r"^.+![A-Z]{1,3}[0-9]{1,7}$")


@dataclass(frozen=True)
class Problem:
    sheet: str
    row: int | None
    reason: str

    def __str__(self) -> str:
        where = f"{self.sheet}, row {self.row}" if self.row else self.sheet
        return f"{where}: {self.reason}"


class LoadRefused(ValueError):
    """Why a rules file was not loaded: every problem found, each with its row."""

    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("; ".join(str(p) for p in problems[:5]))
        self.problems = problems


@dataclass
class _Industry:
    key: str
    name: str
    segment: str


@dataclass
class _Parsed:
    industries: dict[str, _Industry] = field(default_factory=dict)
    mapping: list[tuple[str, str | None, str]] = field(default_factory=list)
    rules: list[tuple[CheckedRule, str | None]] = field(default_factory=list)
    notes: list[tuple[str | None, str]] = field(default_factory=list)
    # A playbook's "look for" passages: what a model reads submissions for (D4), each
    # with the colour of the flag it raises (T13).
    look_fors: list[tuple[str | None, str, FlagColour]] = field(default_factory=list)


def industry_key(name: str) -> str:
    """The key an industry type is known by: its name, lower case, words joined by _."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _sheet(workbook: Any, name: str) -> Any | None:
    return next(
        (s for s in workbook.worksheets if s.title.strip().casefold() == name.casefold()), None
    )


def _rows(sheet: Any) -> tuple[dict[str, int], list[tuple[int, tuple[Any, ...]]]]:
    """The header's columns by lower-case heading, and every non-empty row after it."""
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        return {}, []
    header = {_text(h).casefold(): i for i, h in enumerate(rows[0]) if _text(h)}
    body = [
        (number, row) for number, row in enumerate(rows[1:], start=2) if any(_text(v) for v in row)
    ]
    return header, body


def _get(row: tuple[Any, ...], header: dict[str, int], name: str) -> Any:
    index = header.get(name.casefold())
    if index is None or index >= len(row):
        return None
    return row[index]


def _industries(workbook: Any, problems: list[Problem], parsed: _Parsed) -> None:
    sheet = _sheet(workbook, "Industry types")
    if sheet is None:
        problems.append(Problem("Industry types", None, "an appetite rules file needs this sheet"))
        return
    header, body = _rows(sheet)
    for needed in ("SIC code", "Industry type", "Segment"):
        if needed.casefold() not in header:
            problems.append(Problem(sheet.title, 1, f"no column headed {needed!r}"))
    if problems:
        return
    seen_codes: set[str] = set()
    has_name = "name" in header
    for number, row in body:
        code = _text(_get(row, header, "SIC code"))
        if code.isdigit():
            code = code.zfill(4)
        named = _text(_get(row, header, "Industry type"))
        name = _text(_get(row, header, "Name")) if has_name else named
        key = named if has_name else industry_key(named)
        segment = _text(_get(row, header, "Segment"))
        description = _text(_get(row, header, "Description")) or None
        if not re.fullmatch(r"[0-9]{4}", code):
            problems.append(Problem(sheet.title, number, f"{code!r} is not a four-digit SIC code"))
            continue
        if code in seen_codes:
            problems.append(Problem(sheet.title, number, f"SIC code {code} is listed twice"))
            continue
        if not key or not name or not segment:
            problems.append(
                Problem(sheet.title, number, "an industry type needs its name and segment")
            )
            continue
        if not re.fullmatch(r"[a-z0-9_]+", key):
            problems.append(Problem(sheet.title, number, f"{key!r} is not an industry type key"))
            continue
        known = parsed.industries.get(key)
        if known is not None and (known.name, known.segment) != (name, segment):
            problems.append(
                Problem(sheet.title, number, f"{key} has another name or segment above")
            )
            continue
        seen_codes.add(code)
        parsed.industries[key] = _Industry(key, name, segment)
        parsed.mapping.append((code, description, key))
    if not parsed.mapping:
        problems.append(Problem(sheet.title, None, "no SIC codes"))


def _notes(workbook: Any, problems: list[Problem], parsed: _Parsed, title: str = "Notes") -> None:
    """The notes a file carries; in a playbook, also its "look for" sheet (D4)."""
    sheet = _sheet(workbook, title)
    if sheet is None:
        return
    header, body = _rows(sheet)
    if body and "text" not in header:
        problems.append(Problem(sheet.title, 1, "no column headed 'Text'"))
        return
    look_for = title == "Look for"
    for number, row in body:
        text = _text(_get(row, header, "Text"))
        if not text:
            problems.append(Problem(sheet.title, number, "a note needs its text"))
            continue
        passage = _text(_get(row, header, "Passage")) or None
        if not look_for:
            parsed.notes.append((passage, text))
            continue
        written = _text(_get(row, header, "Colour")).casefold()
        try:
            colour = FlagColour(written) if written else FlagColour.RED
        except ValueError:
            problems.append(
                Problem(sheet.title, number, f"a colour is red or green, not {written!r}")
            )
            continue
        parsed.look_fors.append((passage, text, colour))


_RULE_COLUMNS = ("Name", "Set", "Applies to", "Line", "Outcome", "Message")


def _rules(
    db: Session,
    organisation_id: uuid.UUID,
    kind: ConfigKind,
    workbook: Any,
    problems: list[Problem],
    parsed: _Parsed,
) -> None:
    sheet = _sheet(workbook, "Rules")
    if sheet is None:
        problems.append(Problem("Rules", None, "a rules file needs this sheet"))
        return
    header, body = _rows(sheet)
    for needed in (*_RULE_COLUMNS, "Field 1", "Comparison 1", "Value 1"):
        if needed.casefold() not in header:
            problems.append(Problem(sheet.title, 1, f"no column headed {needed!r}"))
    if problems or not body:
        if not body:
            problems.append(Problem(sheet.title, None, "no rules"))
        return

    beyond = sorted(
        h
        for h in header
        if re.fullmatch(r"(field|comparison|value) ([0-9]+)", h)
        and int(h.rsplit(" ", 1)[1]) > MAX_CONDITIONS
    )
    vocab = vocabulary(db, organisation_id)
    if kind == ConfigKind.APPETITE_RULES:
        # The rules name the industry types this same file lists.
        vocab.industries = {
            k: IndustryType(key=k, name=i.name, segment=i.segment)
            for k, i in parsed.industries.items()
        }
    by_passage: dict[str, tuple[int, str]] = {}
    for number, row in body:
        extra = [h for h in beyond if _text(_get(row, header, h))]
        if extra:
            problems.append(
                Problem(sheet.title, number, f"a rule has at most {MAX_CONDITIONS} conditions")
            )
            continue
        conditions = []
        for n in range(1, MAX_CONDITIONS + 1):
            parts = [_get(row, header, f"{h} {n}") for h in ("Field", "Comparison", "Value")]
            if not any(_text(p) for p in parts):
                continue
            conditions.append((_text(parts[0]), _text(parts[1]), parts[2]))
        spec = RuleSpec(
            name=_text(_get(row, header, "Name")),
            rule_set=_text(_get(row, header, "Set")),
            applies_to=_text(_get(row, header, "Applies to")),
            line=_text(_get(row, header, "Line")) or None,
            conditions=conditions,
            outcome=_text(_get(row, header, "Outcome")),
            message=_text(_get(row, header, "Message")),
            points=_get(row, header, "Points"),
            endorsement_code=_text(_get(row, header, "Endorsement")) or None,
        )
        try:
            checked = check_rule(vocab, kind, spec)
        except RuleRefused as refused:
            problems.extend(Problem(sheet.title, number, r) for r in refused.reasons)
            continue
        passage = _text(_get(row, header, "Passage")) or None
        if passage is not None:
            # Rules that share a passage count once, so they say the same (contract P8).
            first = by_passage.setdefault(passage, (number, checked.outcome))
            if first[1] != checked.outcome:
                problems.append(
                    Problem(
                        sheet.title,
                        number,
                        f"it shares passage {passage} with row {first[0]} but not its outcome",
                    )
                )
                continue
        parsed.rules.append((checked, passage))


def parse(db: Session, organisation_id: uuid.UUID, kind: ConfigKind, content: bytes) -> _Parsed:
    """Read and check a whole rules file. Raises `LoadRefused` with every problem."""
    if kind not in (ConfigKind.APPETITE_RULES, ConfigKind.ENDORSEMENT_RULES, ConfigKind.PLAYBOOK):
        raise LoadRefused([Problem("file", None, f"a {kind} version is not a rules file")])
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:  # openpyxl raises many kinds for a file that is not a workbook
        raise LoadRefused([Problem("file", None, "it is not an Excel workbook (.xlsx)")]) from None
    problems: list[Problem] = []
    parsed = _Parsed()
    if kind == ConfigKind.APPETITE_RULES:
        _industries(workbook, problems, parsed)
        _notes(workbook, problems, parsed)
    if kind == ConfigKind.PLAYBOOK:
        _notes(workbook, problems, parsed)
        _notes(workbook, problems, parsed, "Look for")
    _rules(db, organisation_id, kind, workbook, problems, parsed)
    if kind == ConfigKind.PLAYBOOK:
        _one_colour_a_passage(problems, parsed)
    if problems:
        raise LoadRefused(problems)
    return parsed


_RULE_COLOURS = {"flag": FlagColour.RED, "prefer": FlagColour.GREEN}


def _one_colour_a_passage(problems: list[Problem], parsed: _Parsed) -> None:
    """A passage raises one colour of flag (depth contract T13): its rules and its "look
    for" may not give it two."""
    colours: dict[str, set[FlagColour]] = {}
    for rule, passage in parsed.rules:
        colour = _RULE_COLOURS.get(str(rule.outcome))
        if passage is not None and colour is not None:
            colours.setdefault(passage, set()).add(colour)
    for passage, _, colour in parsed.look_fors:
        if passage is not None:
            colours.setdefault(passage, set()).add(colour)
    for passage, held in colours.items():
        if len(held) > 1:
            problems.append(
                Problem(
                    "Look for", None, f"passage {passage} would raise both a red and a green flag"
                )
            )


def next_number(db: Session, organisation_id: uuid.UUID, kind: ConfigKind) -> int:
    highest = db.scalar(
        select(func.max(ConfigVersion.number)).where(
            ConfigVersion.organisation_id == organisation_id, ConfigVersion.kind == kind
        )
    )
    return (highest or 0) + 1


def current_version(
    db: Session, organisation_id: uuid.UUID, kind: ConfigKind
) -> ConfigVersion | None:
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.organisation_id == organisation_id,
            ConfigVersion.kind == kind,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    )
    return found


def load_rules_file(
    db: Session,
    user: User,
    kind: ConfigKind,
    content: bytes,
    filename: str,
    origin: VersionOrigin = VersionOrigin.RULES_FILE,
) -> ConfigVersion:
    """Load a rules file as a new draft version of `kind`, as `user`. Its rules and notes
    arrive undecided. Raises `LoadRefused`, having written nothing, if any row is wrong."""
    organisation_id = user.organisation_id
    parsed = parse(db, organisation_id, kind, content)
    based_on = current_version(db, organisation_id, kind)
    version = ConfigVersion(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        kind=kind,
        number=next_number(db, organisation_id, kind),
        status=VersionStatus.DRAFT,
        origin=origin,
        based_on_version_id=based_on.id if based_on else None,
        created_by_user_id=user.id,
    )
    db.add(version)
    db.flush()

    for industry in parsed.industries.values():
        db.add(
            IndustryType(
                organisation_id=organisation_id,
                version_id=version.id,
                key=industry.key,
                name=industry.name,
                segment=industry.segment,
            )
        )
    for code, description, key in parsed.mapping:
        db.add(
            SicMapping(
                organisation_id=organisation_id,
                version_id=version.id,
                sic_code=code,
                description=description,
                industry_type_key=key,
            )
        )

    # Each passage the file names, so rules that share one count once (contract P8).
    passages: dict[str, GuidePassage] = {}

    def passage_for(reference: str | None) -> uuid.UUID | None:
        if reference is None:
            return None
        if reference not in passages:
            passages[reference] = GuidePassage(
                id=uuid.uuid4(),
                organisation_id=organisation_id,
                version_id=version.id,
                ordinal=len(passages) + 1,
                kind=PassageKind.TABLE_CELL if _CELL.match(reference) else PassageKind.SENTENCE,
                locator=reference[:120],
                text=reference,
                context=f"Named in the rules file {filename}",
                disposition=PassageDisposition.UNDECIDED,
            )
            db.add(passages[reference])
            # Written now: a note names its passage by key alone, with no relationship to
            # order the two inserts by.
            db.flush()
        return passages[reference].id

    endorsements = {
        e.code: e
        for e in db.scalars(
            select(Endorsement).where(Endorsement.organisation_id == organisation_id)
        )
    }
    for ordinal, (rule, reference) in enumerate(parsed.rules, start=1):
        endorsement_id = None
        if rule.endorsement_code is not None:
            # The catalogue is known by number at home; titles are loaded at work (C8).
            if rule.endorsement_code not in endorsements:
                endorsements[rule.endorsement_code] = Endorsement(
                    id=uuid.uuid4(), organisation_id=organisation_id, code=rule.endorsement_code
                )
                db.add(endorsements[rule.endorsement_code])
            endorsement_id = endorsements[rule.endorsement_code].id
        db.add(
            Rule(
                organisation_id=organisation_id,
                version_id=version.id,
                passage_id=passage_for(reference),
                ordinal=ordinal,
                name=rule.name,
                rule_set=rule.rule_set,
                applies_to=rule.applies_to,
                line=rule.line,
                conditions=rule.conditions,
                outcome=rule.outcome,
                message=rule.message,
                endorsement_id=endorsement_id,
                origin=RuleOrigin.LOADED,
                decision=Decision.UNDECIDED,
            )
        )
    notes: list[tuple[str | None, str, GuideNoteKind, FlagColour | None]] = [
        (r, t, GuideNoteKind.NOTE, None) for r, t in parsed.notes
    ] + [(r, t, GuideNoteKind.LOOK_FOR, c) for r, t, c in parsed.look_fors]
    for reference, text, note_kind, colour in notes:
        db.add(
            GuideNote(
                organisation_id=organisation_id,
                version_id=version.id,
                passage_id=passage_for(reference),
                text=text,
                kind=note_kind,
                colour=colour,
                origin=RuleOrigin.LOADED,
                decision=Decision.UNDECIDED,
            )
        )
    db.flush()
    activity.record(
        db,
        organisation_id=organisation_id,
        action="config.loaded",
        subject_type="config_version",
        subject_id=version.id,
        summary=(
            f"Loaded {filename} as draft {version.number}: {len(parsed.rules)} rules"
            + (f", {len(parsed.mapping)} SIC codes" if parsed.mapping else "")
            + (f", {len(parsed.notes)} notes" if parsed.notes else "")
            + (f", {len(parsed.look_fors)} to look for" if parsed.look_fors else "")
        ),
        user=user,
        details={
            "kind": kind.value,
            "filename": filename,
            "rules": len(parsed.rules),
            "sic_codes": len(parsed.mapping),
            "notes": len(parsed.notes),
            "look_fors": len(parsed.look_fors),
        },
    )
    return version
