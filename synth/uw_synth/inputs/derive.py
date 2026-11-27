"""Derive the rules files, the guide's PDF, the profitability table and the playbook's
expected flags from the owner's workbooks (contract sections 5 and 8). Nothing here is
invented: each appetite and endorsement rule is a mechanical reading of one cell of the
owner's grid.

The playbook is different. Its cells are free text, so what a passage should become (a
rule, a "look for" or a note) cannot be read from the cell: it is written in the answer key
`playbook_key.py`, which the owner confirms. Here the key is only joined to the playbook's
cells, checked to match them one for one, and laid out as `playbook-flags.xlsx`.

    uv run python -m uw_synth.inputs.derive        # rewrite every derived file

A test checks that the committed files are what this writes; edit the owner's workbooks,
never the derived files.

The owner's grid as rules (contract section 5):

    Preferred    on that line, industry type equals the row's   prefer   "Preferred"
    Considered   the same                                       consider "Considered"
    Undesirable  the same                                       decline  "Undesirable"
    N/A          the same                                       na       "N/A for this class"
    Commentary   on the submission, the same condition          comment  the text as written

Each status is a tier of its own (depth contract T1, T2); a rule takes no points.
"""

from __future__ import annotations

import csv
import io
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook

from uw_synth import vocab
from uw_synth.documents.pdf import MARGIN, PdfWriter
from uw_synth.inputs import (
    APPETITE_GUIDE,
    APPETITE_GUIDE_PDF,
    APPETITE_RULES,
    ENDORSEMENT_RULES,
    ENDORSEMENTS,
    PLAYBOOK,
    PLAYBOOK_FLAGS,
    PROFITABILITY_TABLE,
    industry_key,
)
from uw_synth.inputs.playbook_key import KEY, LookFor, Rule

# The grid's column headings and the lines they mean.
LINE_COLUMNS = {
    "General Liability": "general_liability",
    "Auto": "commercial_auto",
    "Workers Compensation": "workers_compensation",
    "Umbrella/ Excess": "excess",
    "Property": "property",
}
STATUS_RULES = {
    "Preferred": ("prefer", "Preferred"),
    "Considered": ("consider", "Considered"),
    "Undesirable": ("decline", "Undesirable"),
    "N/A": ("na", "N/A for this class"),
}
LINE_NAMES = {
    "general_liability": "general liability",
    "commercial_auto": "commercial auto",
    "workers_compensation": "workers compensation",
    "excess": "excess",
    "property": "property",
}
RULE_COLUMNS = [
    "Rule", "Name", "Set", "Passage", "Applies to", "Line",
    "Field 1", "Comparison 1", "Value 1", "Field 2", "Comparison 2", "Value 2",
    "Field 3", "Comparison 3", "Value 3", "Field 4", "Comparison 4", "Value 4",
    "Outcome", "Points", "Endorsement", "Message",
]  # fmt: skip


@dataclass(frozen=True)
class Industry:
    key: str
    name: str
    segment: str


@dataclass(frozen=True)
class Mapping:
    sic_code: str
    description: str
    industry: Industry


@dataclass(frozen=True)
class GridCell:
    locator: str  # "Sheet!E6"
    industry: Industry
    column: str  # the column heading as written
    text: str  # the cell as written


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def read_mapping(path: Path = APPETITE_GUIDE) -> list[Mapping]:
    sheet = load_workbook(path)["Synthetic SIC Mapping"]
    header = next(
        r for r in range(1, sheet.max_row + 1) if _text(sheet.cell(r, 2).value) == "Submission SIC"
    )
    mappings = []
    for r in range(header + 1, sheet.max_row + 1):
        code = _text(sheet.cell(r, 2).value)
        if not code:
            continue
        segment, name = _text(sheet.cell(r, 4).value), _text(sheet.cell(r, 5).value)
        mappings.append(
            Mapping(
                code, _text(sheet.cell(r, 3).value), Industry(industry_key(name), name, segment)
            )
        )
    return mappings


def read_grid(path: Path = APPETITE_GUIDE) -> tuple[list[GridCell], list[GridCell]]:
    """The status cells and the commentary cells of the owner's grid."""
    sheet = load_workbook(path)["Synthetic Appetite"]
    header = next(
        r for r in range(1, sheet.max_row + 1) if _text(sheet.cell(r, 3).value) == "Sub-Industry"
    )
    columns = {
        c: _text(sheet.cell(header, c).value)
        for c in range(1, sheet.max_column + 1)
        if _text(sheet.cell(header, c).value) in LINE_COLUMNS
    }
    commentary_column = next(
        c
        for c in range(1, sheet.max_column + 1)
        if _text(sheet.cell(header, c).value).startswith("Commentary")
    )
    statuses: list[GridCell] = []
    commentary: list[GridCell] = []
    segment = ""
    for r in range(header + 1, sheet.max_row + 1):
        name = _text(sheet.cell(r, 3).value)
        segment = _text(sheet.cell(r, 2).value) or segment
        if not name:
            continue
        industry = Industry(industry_key(name), name, segment)
        for c, heading in columns.items():
            cell = sheet.cell(r, c)
            statuses.append(GridCell(f"{sheet.title}!{cell.coordinate}", industry, heading,
                                     _text(cell.value)))  # fmt: skip
        note = sheet.cell(r, commentary_column)
        if _text(note.value):
            commentary.append(
                GridCell(
                    f"{sheet.title}!{note.coordinate}", industry, "Commentary", _text(note.value)
                )
            )
    return statuses, commentary


def appetite_rules() -> list[list[Any]]:
    """One row per rule, in the rules file's columns."""
    statuses, commentary = read_grid()
    rows: list[list[Any]] = []
    for cell in statuses:
        line = LINE_COLUMNS[cell.column]
        outcome, message = STATUS_RULES[cell.text]
        rows.append(
            _rule(
                f"A{len(rows) + 1:03d}",
                f"{cell.industry.name}: {LINE_NAMES[line]}",
                "Appetite grid",
                cell.locator,
                "line",
                line,
                cell.industry.key,
                outcome,
                "",
                message,
            )
        )
    for cell in commentary:
        rows.append(
            _rule(
                f"A{len(rows) + 1:03d}",
                f"{cell.industry.name}: commentary",
                "Class commentary",
                cell.locator,
                "submission",
                "",
                cell.industry.key,
                "comment",
                "",
                cell.text,
            )
        )
    return rows


def _rule(rule: str, name: str, rule_set: str, passage: str, applies_to: str, line: str,
          industry: str, outcome: str, endorsement: str, message: str) -> list[Any]:  # fmt: skip
    conditions = ["industry_type", "equals", industry] + [""] * 9
    return [rule, name, rule_set, passage, applies_to, line, *conditions, outcome, "",
            endorsement, message]  # fmt: skip


def endorsement_rules() -> list[list[Any]]:
    sheet = load_workbook(ENDORSEMENTS)["Sheet1"]
    header = next(
        r for r in range(1, sheet.max_row + 1) if _text(sheet.cell(r, 2).value) == "Sub-Industry"
    )
    columns = {
        c: _text(sheet.cell(header, c).value)
        for c in range(1, sheet.max_column + 1)
        if _text(sheet.cell(header, c).value) in LINE_COLUMNS
    }
    rows: list[list[Any]] = []
    for r in range(header + 1, sheet.max_row + 1):
        name = _text(sheet.cell(r, 2).value)
        if not name:
            continue
        for c, heading in columns.items():
            cell = sheet.cell(r, c)
            line = LINE_COLUMNS[heading]
            for code in (x.strip() for x in _text(cell.value).split(",") if x.strip()):
                rows.append(
                    _rule(
                        f"E{len(rows) + 1:03d}",
                        f"{name}: {LINE_NAMES[line]}: endorsement {code}",
                        "Endorsement grid",
                        f"{sheet.title}!{cell.coordinate}",
                        "line",
                        line,
                        industry_key(name),
                        "recommend",
                        code,
                        f"Recommended for {name} on {LINE_NAMES[line]}",
                    )
                )
    return rows


def _industry_rows() -> list[list[Any]]:
    return [
        [m.sic_code, m.description, m.industry.key, m.industry.name, m.industry.segment]
        for m in read_mapping()
    ]


def rules_workbook(rows: list[list[Any]], *, with_industries: bool) -> Workbook:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Rules"
    sheet.append(RULE_COLUMNS)
    for row in rows:
        sheet.append(row)
    if with_industries:
        industries = workbook.create_sheet("Industry types")
        industries.append(["SIC code", "Description", "Industry type", "Name", "Segment"])
        for row in _industry_rows():
            industries.append(row)
        notes = workbook.create_sheet("Notes")
        notes.append(["Passage", "Text"])
    return workbook


def workbook_values(path: Path) -> dict[str, list[list[Any]]]:
    """Every sheet's cell values, for comparing two workbooks without their timestamps."""
    workbook = load_workbook(path)
    return {
        sheet.title: [list(row) for row in sheet.iter_rows(values_only=True)]
        for sheet in workbook.worksheets
    }


def guide_pdf() -> bytes:
    """The appetite guide as a short document: a passage per status and commentary."""
    statuses, commentary = read_grid()
    notes = {c.industry.key: c.text for c in commentary}
    codes: dict[str, list[str]] = {}
    for m in read_mapping():
        codes.setdefault(m.industry.key, []).append(m.sic_code)
    pdf = PdfWriter("Middle market appetite guide (synthetic)")
    pdf.line("Middle market appetite guide", size=15, bold=True)
    pdf.line("SYNTHETIC DEMO. Invented for testing; not underwriting guidance.", size=8)
    pdf.down(6)
    pdf.line(
        "For each class: the lines we prefer, consider, find undesirable or do not write.",
        size=9,
    )
    pdf.down(4)
    by_industry: dict[str, list[GridCell]] = {}
    for cell in statuses:
        by_industry.setdefault(cell.industry.key, []).append(cell)
    segment = ""
    for key, cells in by_industry.items():
        industry = cells[0].industry
        if pdf.ensure(110):
            pass
        if industry.segment != segment:
            segment = industry.segment
            pdf.down(4)
            pdf.line(segment, size=12, bold=True)
        pdf.line(f"{industry.name} (SIC {', '.join(codes.get(key, []))})", size=10, bold=True)
        for cell in cells:
            pdf.put(MARGIN + 12, f"- {cell.column.replace('Umbrella/ ', 'Umbrella/')}: {cell.text}")
            pdf.down(12)
        if key in notes:
            pdf.put(MARGIN + 12, f"- Commentary: {notes[key]}")
            pdf.down(12)
        pdf.down(4)
    return pdf.finish()


def profitability_rows(seed: int = 20261114) -> list[list[str]]:
    """A tier from 1 (best) to 4 and a note per line, state and industry type: synthetic,
    a lookup for triage only. Never a premium."""
    rng = random.Random(f"{seed}:profitability")
    states = sorted({city[1] for city in vocab.CITIES})
    rows = []
    for line in LINE_COLUMNS.values():
        for state in states:
            for sub in vocab.SUB_INDUSTRIES:
                tier = rng.choices(["1", "2", "3", "4"], weights=[2, 4, 3, 1])[0]
                rows.append([line, state, sub.key, tier, "Synthetic"])
    return rows


def profitability_csv() -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["line", "state", "industry_type", "tier", "note"])
    writer.writerows(profitability_rows())
    return out.getvalue()


# -- the playbook ------------------------------------------------------------------

PLAYBOOK_SHEET = "Synthetic Playbook"
ALL_INDUSTRIES = "All industries"  # a row for every industry type: no industry condition
PLAYBOOK_COLUMNS = {
    "Rules": RULE_COLUMNS,
    "Look for": ["Look for", "Passage", "Industry type", "Line", "Text", "Colour"],
    "Notes": ["Passage", "Text"],
}


@dataclass(frozen=True)
class PlaybookCell:
    locator: str  # "Synthetic Playbook!D5"
    segment: str
    sub_industry: str
    column: str  # the column heading as written
    text: str  # the cell as written


def read_playbook(path: Path = PLAYBOOK) -> list[PlaybookCell]:
    """Every filled cell under the header row in the line columns, row by row."""
    sheet = load_workbook(path)[PLAYBOOK_SHEET]
    header = next(
        r for r in range(1, sheet.max_row + 1) if _text(sheet.cell(r, 3).value) == "Sub-Industry"
    )
    columns = {
        c: _text(sheet.cell(header, c).value)
        for c in range(1, sheet.max_column + 1)
        if _text(sheet.cell(header, c).value) in LINE_COLUMNS
    }
    cells: list[PlaybookCell] = []
    for r in range(header + 1, sheet.max_row + 1):
        segment, name = _text(sheet.cell(r, 2).value), _text(sheet.cell(r, 3).value)
        for c, heading in columns.items():
            cell = sheet.cell(r, c)
            if _text(cell.value):
                cells.append(PlaybookCell(f"{sheet.title}!{cell.coordinate}", segment, name,
                                          heading, _text(cell.value)))  # fmt: skip
    return cells


def playbook_flags(path: Path = PLAYBOOK) -> dict[str, list[list[Any]]]:
    """The playbook's cells joined to the answer key, in the three sheets' rows."""
    cells = read_playbook(path)
    unkeyed = [c.locator for c in cells if c.locator not in KEY]
    if unkeyed:
        raise ValueError(f"No entry in playbook_key.py for the playbook cell {', '.join(unkeyed)}")
    empty = sorted(set(KEY) - {c.locator for c in cells})
    if empty:
        raise ValueError(f"playbook_key.py has an entry for {', '.join(empty)}, an empty cell")
    sheets: dict[str, list[list[Any]]] = {name: [] for name in PLAYBOOK_COLUMNS}
    for cell in cells:
        entry = KEY[cell.locator]
        line = LINE_COLUMNS[cell.column]
        if isinstance(entry, Rule):
            conditions = [v for condition in entry.conditions for v in condition]
            conditions += [""] * (12 - len(conditions))
            sheets["Rules"].append(
                [f"P{len(sheets['Rules']) + 1:03d}", f"{cell.sub_industry}: {cell.column.lower()}",
                 "Playbook", cell.locator, entry.applies_to, entry.line, *conditions,
                 entry.outcome, "", "", entry.message]
            )  # fmt: skip
        elif isinstance(entry, LookFor):
            industry = (
                "" if cell.sub_industry == ALL_INDUSTRIES else industry_key(cell.sub_industry)
            )
            sheets["Look for"].append(
                [f"L{len(sheets['Look for']) + 1:03d}", cell.locator, industry, line, entry.text,
                 entry.colour]
            )  # fmt: skip
        else:
            sheets["Notes"].append([cell.locator, cell.text])
    return sheets


def playbook_workbook(sheets: dict[str, list[list[Any]]]) -> Workbook:
    workbook = Workbook()
    first = workbook.active
    assert first is not None
    workbook.remove(first)
    for name, columns in PLAYBOOK_COLUMNS.items():
        sheet = workbook.create_sheet(name)
        sheet.append(columns)
        for row in sheets[name]:
            sheet.append(row)
    return workbook


def main() -> None:
    rules_workbook(appetite_rules(), with_industries=True).save(APPETITE_RULES)
    rules_workbook(endorsement_rules(), with_industries=False).save(ENDORSEMENT_RULES)
    APPETITE_GUIDE_PDF.write_bytes(guide_pdf())
    PROFITABILITY_TABLE.write_text(profitability_csv())
    playbook_workbook(playbook_flags()).save(PLAYBOOK_FLAGS)
    print(
        f"Wrote {APPETITE_RULES.name}, {ENDORSEMENT_RULES.name}, {APPETITE_GUIDE_PDF.name}, "
        f"{PROFITABILITY_TABLE.name} and {PLAYBOOK_FLAGS.name}"
    )


if __name__ == "__main__":
    main()
