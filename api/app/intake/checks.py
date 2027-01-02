"""Checks applied to every extraction provider's output. Nothing is trusted unchecked.

Whatever the provider, built-in or plugged in, its values pass through here
before they become facts:

- each value names a field the schema has, and can be read as that field's type;
- the quoted text is on the stated page or in the stated cell;
- loss-run claims add up to the stated totals, and each has a status and a date;
- a loss run is by line of business: it gives its policy periods for each line it lists;
- a statement of values adds up to its stated total;
- values agree across the documents of one submission.

A failed check never drops a value silently. It becomes a finding on the run
and a flag on the fact, for a person to resolve.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from app.enums import DocumentType, Evidence
from app.extraction import fields, sheets
from app.extraction.fields import Path
from app.extraction.interface import ExtractedValue, ExtractionResult, StoredDocument

Severity = Literal["error", "warning", "info"]

DEFAULT_CONFIDENCE = Decimal("0.500")
UNFOUND_CONFIDENCE = Decimal("0.300")
CROSS_DOCUMENT_PREFIX = "Across documents: "
ADDRESS_PARTS = ("street", "city", "state", "postal_code")
About = tuple[str, str, int | None]
Said = tuple["DocumentValues | None", Any]


@dataclass
class Finding:
    code: str
    severity: Severity
    message: str
    fields: list[str] = field(default_factory=list)
    # Across documents: the value it is about (record, field, number of the premises), and
    # what each paper says of it, by document; "" is the broker's email.
    about: About | None = None
    said: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if k not in ("about", "said")}


@dataclass
class CheckedValue:
    path: Path
    raw: ExtractedValue
    value: Any  # typed: Decimal, date, int, bool, str or list[str]
    evidence: Evidence
    confidence: Decimal
    flags: list[str] = field(default_factory=list)


def _squash(text: str) -> str:
    """Text with case and all spacing removed, so line breaks in a PDF do not matter."""
    return re.sub(r"\s+", "", text).lower()


class _Evidence:
    """Looks up quoted evidence in a document's pages or cells."""

    def __init__(self, document: StoredDocument | None) -> None:
        self._document = document
        self._pages = (
            {page.number: _squash(page.text) for page in document.pages} if document else {}
        )
        self._cells: sheets.CellValues | None = None
        if document and document.is_spreadsheet:
            try:
                self._cells = document.cell_values()
            except ValueError:  # unreadable or too large: no cell can be found in it
                self._cells = None

    def verify(self, value: ExtractedValue) -> Evidence:
        quote = (value.quote or "").strip()
        if not quote or (value.page is None and value.cell is None):
            return Evidence.UNEVIDENCED
        if self._document is None:
            # A delivered value that cites a page of a document that was not delivered.
            return Evidence.NOT_FOUND
        if value.cell is not None:
            if self._cells is None:
                return Evidence.NOT_FOUND
            found = sheets.cell_text(self._cells.get(value.cell))
            return (
                Evidence.VERIFIED
                if found and _squash(found) == _squash(quote)
                else Evidence.NOT_FOUND
            )
        page = self._pages.get(value.page or 0)
        if page is None:
            return Evidence.NOT_FOUND
        return Evidence.VERIFIED if _squash(quote) in page else Evidence.NOT_FOUND


# A number as a document prints it: "$1,250,000.00", "(5,000)", "15%", "2.5M".
# A suffix like "sf" must never make the match give back a digit. A single B
# means billions only against the number ("Building 2 B" names a building).
_NUMBER = re.compile(
    r"(?P<number>\d[\d,]*+(?:\.\d++)?)"
    r"(?P<unit>b\b|\s*(?:%|(?:k|thousand|mm?|mil|mill|million|bn|billion)\b))?",
    re.IGNORECASE,
)
_SCALE = {
    "k": 1000, "thousand": 1000,
    "m": 10**6, "mm": 10**6, "mil": 10**6, "mill": 10**6, "million": 10**6,
    "b": 10**9, "bn": 10**9, "billion": 10**9,
}  # fmt: skip

# A date as a document prints it: 2026-03-01, 3/1/2026, 3/1/26, 03-01-2026, 1-Mar-2026,
# March 1, 2026 and 1 March 2026.
_DATE = re.compile(
    r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}-[a-z]{3}-\d{2,4}"
    r"|[a-z]{3,9}\.?\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[a-z]{3,9}\.?,?\s+\d{4}",
    re.IGNORECASE,
)
_DATE_FORMATS = (
    "%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%m-%d-%y", "%d-%b-%Y", "%d-%b-%y",
    "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y",
)  # fmt: skip


def _numbers_in(quote: str) -> set[Decimal]:
    """Every number the quote shows: scaled by its unit ("2.5M"); a percentage both as
    printed and as a fraction ("15%" shows 15 and 0.15)."""
    found: set[Decimal] = set()
    for match in _NUMBER.finditer(quote):
        number = Decimal(match["number"].replace(",", ""))
        unit = (match["unit"] or "").strip().lower()
        if unit in _SCALE:
            # "2.5M" shows 2,500,000 only: 2.5 would be the magnitude error to catch.
            found.add(number * _SCALE[unit])
            continue
        found.add(number)
        if unit == "%":
            found.add(number / 100)
    return found


def _dates_in(quote: str) -> set[date]:
    found: set[date] = set()
    for match in _DATE.finditer(quote):
        text = " ".join(match[0].replace(".", "").replace(",", " ").split())
        for pattern in _DATE_FORMATS:
            try:
                found.add(datetime.strptime(text, pattern).date())
                break
            except ValueError:
                continue
    return found


_ROW_NAMES = {"vehicle_list": "vehicles", "underlying": "underlying policies"}
_ANSWERS = {"boolean": "answer", "choice": "choice", "lines": "line", "date": "date"}


def _quote_shows(kind: str, value: Any, quote: str) -> bool | None:
    """Whether the quote shows this value: a number the quote prints must equal it, not
    merely share its digits, and so must a date. None for the types a quote cannot be
    compared with by code (text, yes or no, a choice), which a person reads."""
    if kind != "text" and not fields.says_something(quote):
        return False
    if kind in ("money", "number", "integer"):
        return abs(Decimal(value)) in {abs(n) for n in _numbers_in(quote)}
    if kind == "date":
        return value in _dates_in(quote)
    return None


def check_result(
    document: StoredDocument | None,
    kind: DocumentType | None,
    result: ExtractionResult,
    custom: Callable[[str], Path | None] | None = None,
) -> tuple[list[CheckedValue], list[Finding]]:
    """Validate one provider result. Returns the usable values and what was found wrong.

    For a document's reading, `document` is the file and `kind` its type, which limits the
    fields it may fill. For an outside delivery's values, both may be None: every field of
    the schema is then allowed, and a value with no page or quote is unevidenced.
    `custom` resolves an added field's path (``custom.<key>``) to its schema path, so a
    delivery can supply the fields the configuration owner added."""
    findings: list[Finding] = []
    checked: dict[str, CheckedValue] = {}
    marks: dict[tuple[str, str], Finding] = {}
    evidence = _Evidence(document)

    for raw in result.values:
        path = fields.parse_path(raw.field, kind)
        if path is None and custom is not None and raw.field.startswith("custom."):
            path = custom(raw.field)
        if path is None:
            findings.append(
                Finding(
                    "unknown_field",
                    "warning",
                    f"The provider returned a field the schema does not have: {raw.field}",
                )
            )
            continue
        if kind is not None and raw.value is None and raw.cell:
            findings.append(
                Finding(
                    "cell_not_read",
                    "error",
                    f"{path.text}: not read, because the place the reader gave, {raw.cell!r}, "
                    "is not one cell: look it up in the file",
                    [path.text],
                )
            )
            continue
        if path.text in checked:
            findings.append(
                Finding(
                    "duplicate_field",
                    "warning",
                    f"The provider returned {path.text} more than once; the first is kept",
                    [path.text],
                )
            )
            continue
        try:
            value, unknown = fields.read(path.spec, raw.value)
        except ValueError as exc:
            label = path.spec.label.lower()
            shown = fields.shown(raw.value)
            invalid = Finding(
                "invalid_value",
                "error",
                f"{path.text}: {shown} is not a valid {label} ({exc})",
                [path.text],
            )
            if (
                path.index is not None
                and isinstance(raw.value, str)
                and not fields.says_something(raw.value)
            ):
                column = f"{path.group.prefix}.{path.spec.name}"
                first = marks.setdefault((column, raw.value), invalid)
                if first is not invalid:
                    first.fields.append(path.text)
                    why = (
                        "says neither yes nor no"
                        if path.spec.type == "boolean"
                        else f"is not a valid {label}"
                    )
                    prefix = path.group.prefix
                    rows = _ROW_NAMES.get(prefix, prefix.replace("_", " "))
                    first.message = (
                        f"{column}: {shown} {why}, so it is unknown for {len(first.fields)} {rows}"
                    )
                    continue
            findings.append(invalid)
            continue
        for line in unknown:
            findings.append(
                Finding(
                    "line_not_written",
                    "warning",
                    f"{path.text}: the workbench has no line for {fields.shown(line)}; "
                    "the other lines were read",
                    [path.text],
                )
            )
        # Readable, but outside the field's range or worth a look: kept, and flagged
        # (depth contract 13). A person may still confirm it.
        reason = fields.out_of_range(path.spec, value)
        if reason is not None:
            findings.append(
                Finding(
                    "out_of_range",
                    "warning",
                    fields.out_of_range_flag(path.text, value, reason),
                    [path.text],
                )
            )
        doubts = fields.doubts(path.spec, value)
        for doubt in doubts:
            findings.append(
                Finding("negative_value", "warning", f"{path.text}: {doubt}", [path.text])
            )

        found = evidence.verify(raw)
        confidence = (
            Decimal(str(round(raw.confidence, 3)))
            if raw.confidence is not None
            else DEFAULT_CONFIDENCE
        )
        confidence = min(max(confidence, Decimal(0)), Decimal(1))
        flags: list[str] = list(doubts)  # the same words as on a person's value
        if found == Evidence.NOT_FOUND:
            where = raw.cell or f"page {raw.page}"
            flags.append(f"The quoted text was not found at {where}")
            confidence = min(confidence, UNFOUND_CONFIDENCE)
        elif found == Evidence.UNEVIDENCED:
            flags.append("The provider gave no page, cell or quote for this value")
            confidence = min(confidence, DEFAULT_CONFIDENCE)
        elif _quote_shows(path.spec.type, value, raw.quote or "") is False:
            what = _ANSWERS.get(path.spec.type, "number")
            flags.append(f"The quoted text {raw.quote!r} does not show this {what}")
            confidence = min(confidence, UNFOUND_CONFIDENCE)
            findings.append(
                Finding(
                    "quote_value_mismatch",
                    "warning",
                    f"{path.text}: the quote {raw.quote!r} does not show the value "
                    f"{fields.to_json(value)}",
                    [path.text],
                )
            )
        checked[path.text] = CheckedValue(path, raw, value, found, confidence, flags)

    values = list(checked.values())
    if not values:
        findings.append(
            Finding(
                "no_values", "error", "The provider returned no usable values for this document"
            )
        )
    unfound = [v.path.text for v in values if v.evidence == Evidence.NOT_FOUND]
    if unfound:
        findings.append(
            Finding(
                "evidence_not_found",
                "error",
                f"{len(unfound)} value(s) quote text that is not on the stated page or cell",
                unfound,
            )
        )
    unevidenced = [v.path.text for v in values if v.evidence == Evidence.UNEVIDENCED]
    if unevidenced:
        findings.append(
            Finding(
                "unevidenced",
                "warning",
                f"{len(unevidenced)} value(s) came without a page, cell or quote",
                unevidenced,
            )
        )

    if not values:
        return values, findings
    # A delivery has no document type: it gets the checks for whatever it carries.
    prefixes = {v.path.group.prefix for v in values}
    if kind == DocumentType.LOSS_RUN or (kind is None and prefixes & {"claims", "loss_run"}):
        findings.extend(_loss_run(values))
    if kind == DocumentType.STATEMENT_OF_VALUES or (kind is None and prefixes & {"sov"}):
        findings.extend(_statement_of_values(values))
    if "exposure_periods" in prefixes:
        findings.extend(_overlapping_years(values))

    # A finding about particular fields is also a flag on each of them.
    by_path = {v.path.text: v for v in values}
    for finding in findings:
        if finding.code in (
            "evidence_not_found",
            "unevidenced",
            "quote_value_mismatch",
            "negative_value",
        ):
            continue  # already flagged value by value above
        for name in finding.fields:
            if name in by_path and finding.message not in by_path[name].flags:
                by_path[name].flags.append(finding.message)
    return values, findings


def _items(values: list[CheckedValue], prefix: str) -> dict[int, dict[str, Any]]:
    items: dict[int, dict[str, Any]] = {}
    for value in values:
        if value.path.group.prefix == prefix and value.path.index is not None:
            items.setdefault(value.path.index, {})[value.path.spec.name] = value.value
    return dict(sorted(items.items()))


def _single(values: list[CheckedValue], prefix: str) -> dict[str, Any]:
    return {v.path.spec.name: v.value for v in values if v.path.group.prefix == prefix}


def _money(amount: Decimal) -> str:
    return f"{amount:,.2f}"


LOSS_RUN_BY_LINE = "Loss run needs to be by line of business"


def _not_by_line(
    claims: dict[int, dict[str, Any]], periods: dict[int, dict[str, Any]]
) -> str | None:
    """Why a loss run is not by line of business, or None when it is: it must give its
    policy periods by line, and for every line it lists a claim on. Without them a year
    with no claims cannot be told from a year the loss run leaves out."""
    stated = {str(p["line"]) for p in periods.values() if p.get("line")}
    if not stated:
        return f"{LOSS_RUN_BY_LINE}: it gives no policy periods by line"
    without = sorted({str(c["line"]) for c in claims.values() if c.get("line")} - stated)
    if without:
        named = ", ".join(line.replace("_", " ") for line in without)
        return f"{LOSS_RUN_BY_LINE}: it lists {named} claims but gives no policy periods for them"
    return None


def _loss_run(values: list[CheckedValue]) -> list[Finding]:
    findings: list[Finding] = []
    claims = _items(values, "claims")
    stated = _single(values, "loss_run")
    problem = _not_by_line(claims, _items(values, "loss_periods"))
    if problem:
        findings.append(Finding("loss_run_not_by_line", "error", problem))

    for index, claim in claims.items():
        missing = [
            name for name in ("claim_number", "status", "date_of_loss") if claim.get(name) is None
        ]
        if missing:
            label = claim.get("claim_number") or f"claim {index + 1}"
            findings.append(
                Finding(
                    "claim_incomplete",
                    "error",
                    f"{label} has no {' or '.join(m.replace('_', ' ') for m in missing)}",
                    [f"claims[{index}].{name}" for name in claim],
                )
            )
    numbers = [c["claim_number"] for c in claims.values() if c.get("claim_number")]
    repeated = sorted({n for n in numbers if numbers.count(n) > 1})
    if repeated:
        findings.append(
            Finding(
                "claim_repeated",
                "error",
                f"Claim number(s) appear more than once: {', '.join(repeated)}",
                [
                    f"claims[{i}].claim_number"
                    for i, c in claims.items()
                    if c.get("claim_number") in repeated
                ],
            )
        )

    # A claim with no paid or reserved amount makes that total unknown: missing is not zero.
    paid_known = all(c.get("paid") is not None for c in claims.values())
    reserved_known = all(c.get("reserved") is not None for c in claims.values())
    paid = sum((c["paid"] for c in claims.values() if c.get("paid") is not None), Decimal(0))
    reserved = sum(
        (c["reserved"] for c in claims.values() if c.get("reserved") is not None), Decimal(0)
    )
    comparisons = [
        ("total_paid", "paid", paid, paid_known),
        ("total_reserved", "reserved", reserved, reserved_known),
        ("total_incurred", "incurred", paid + reserved, paid_known and reserved_known),
    ]
    for name, word, added, known in comparisons:
        total = stated.get(name)
        if total is not None and not known:
            findings.append(
                Finding(
                    "cannot_reconcile",
                    "warning",
                    f"A claim has no {word if word != 'incurred' else 'paid or reserved'}"
                    f" amount, so the stated total {word} cannot be reconciled",
                    [f"loss_run.{name}"],
                )
            )
        elif total is not None and total != added:
            findings.append(
                Finding(
                    "totals_disagree",
                    "error",
                    f"Claims add up to {_money(added)} {word}, but the loss run states "
                    f"{_money(total)}",
                    [f"loss_run.{name}"],
                )
            )
    count = stated.get("claim_count")
    if count is not None and count != len(claims):
        findings.append(
            Finding(
                "claim_count_disagrees",
                "error",
                f"{len(claims)} claim(s) were read, but the loss run states {count}",
                ["loss_run.claim_count"],
            )
        )
    if not any(name in stated for name, _, _, _ in comparisons):
        findings.append(
            Finding(
                "no_stated_totals",
                "info",
                "The loss run states no totals, so the claims could not be reconciled",
            )
        )
    return findings


def _overlapping_years(values: list[CheckedValue]) -> list[Finding]:
    """Two earlier years of the same line and measure whose dates overlap (exposure
    research 6.3). Both are kept; a person settles which is right."""
    findings: list[Finding] = []
    rows = [
        (i, item)
        for i, item in _items(values, "exposure_periods").items()
        if {"line", "measure", "period_start", "period_end"} <= set(item)
    ]
    for n, (i, a) in enumerate(rows):
        for j, b in rows[n + 1 :]:
            same = a["line"] == b["line"] and a["measure"] == b["measure"]
            if same and a["period_start"] < b["period_end"] and b["period_start"] < a["period_end"]:
                findings.append(
                    Finding(
                        "exposure_years_overlap",
                        "warning",
                        f"Earlier years {i + 1} and {j + 1} of the same line and measure overlap",
                        [
                            f"exposure_periods[{i}].period_start",
                            f"exposure_periods[{j}].period_start",
                        ],
                    )
                )
    return findings


def _statement_of_values(values: list[CheckedValue]) -> list[Finding]:
    buildings = _items(values, "buildings")
    stated = _single(values, "sov").get("total_insured_value")
    parts = ("building_value", "contents_value", "business_income_value")
    known = all(b.get(name) is not None for b in buildings.values() for name in parts)
    added = sum(
        (b[name] for b in buildings.values() for name in parts if b.get(name) is not None),
        Decimal(0),
    )
    if stated is not None and not known:
        # Missing is not zero: a building without a value makes the total unknown.
        return [
            Finding(
                "cannot_reconcile",
                "warning",
                "A building has no building, contents or business income value, so the stated "
                "total cannot be reconciled",
                ["sov.total_insured_value"],
            )
        ]
    if stated is None:
        return [
            Finding(
                "no_stated_totals",
                "info",
                "The statement of values states no total, so the rows could not be reconciled",
            )
        ]
    if stated != added:
        return [
            Finding(
                "totals_disagree",
                "error",
                f"Building rows add up to {_money(added)}, but the stated total insured "
                f"value is {_money(stated)}",
                ["sov.total_insured_value"],
            )
        ]
    return []


# -- across the documents of one submission --------------------------------------


@dataclass
class DocumentValues:
    """The typed values one document's latest successful run produced."""

    document_id: uuid.UUID
    filename: str
    kind: DocumentType
    values: dict[str, Any]

    def items(self, prefix: str) -> dict[int, dict[str, Any]]:
        items: dict[int, dict[str, Any]] = {}
        for path, value in self.values.items():
            parsed = fields.parse_path(path, self.kind)
            if parsed and parsed.group.prefix == prefix and parsed.index is not None:
                items.setdefault(parsed.index, {})[parsed.spec.name] = value
        return items


def name_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _current_carriers(
    documents: list[DocumentValues], lines: list[str] | None, effective: date | None
) -> list[tuple[DocumentValues, str]]:
    """An undated run may be current. The issuer can be an administrator, so prefer
    the carrier on the policy period itself."""
    periods = [
        (doc, period)
        for doc in documents
        if doc.kind == DocumentType.LOSS_RUN
        for period in doc.items("loss_periods").values() or [{}]
        if not lines or not period.get("line") or period["line"] in lines
    ]
    effective = effective or max(
        (p["period_end"] for _, p in periods if p.get("period_end")), default=None
    )
    # Compare the components so that a February 29 anniversary also works in a shorter year.
    cutoff = (effective.year - 1, effective.month, effective.day) if effective else None
    current: list[tuple[DocumentValues, str]] = []
    for document, period in periods:
        end = period.get("period_end")
        if cutoff and end and (end.year, end.month, end.day) <= cutoff:
            continue
        carrier = period.get("carrier") or document.values.get("loss_run.carrier")
        if carrier and (document, carrier) not in current:
            current.append((document, carrier))
    return current


def cross_document(
    documents: list[DocumentValues], email_reading: dict[str, Any] | None = None
) -> list[Finding]:
    """Do the documents of one submission say the same thing?"""
    findings: list[Finding] = []

    def disagreement(
        code: str, what: str, said: list[Said], path: str, about: About | None = None
    ) -> None:
        said = [(p, fields.to_json(value)) for p, value in said]
        detail = "; ".join(f"{p.filename if p else "the broker's email"} says {v}" for p, v in said)
        message = f"{CROSS_DOCUMENT_PREFIX}{what} differs: {detail}"
        kind, _, name = path.partition(".")
        papers = {str(p.document_id) if p else "": value for p, value in said}
        about = about or (kind, name, None)
        findings.append(Finding(code, "error", message, [path], about, papers))

    # Named insured: application, statement of values, loss run and the email.
    names: list[Said] = []
    for document in documents:
        for path in ("insured.legal_name", "sov.insured_name", "loss_run.insured_name"):
            if path in document.values:
                names.append((document, document.values[path]))
    if email_reading and email_reading.get("insured_name"):
        names.append((None, email_reading["insured_name"]))
    if len({name_key(str(name)) for _, name in names}) > 1:
        disagreement("insured_name_differs", "The named insured", names, "insured.legal_name")

    application = next((d for d in documents if d.kind == DocumentType.APPLICATION), None)

    emailed = None
    if application and email_reading and email_reading.get("effective_date"):
        stated = application.values.get("submission.effective_date")
        try:
            emailed = fields.coerce(
                fields.SUBMISSION.field("effective_date"),  # type: ignore[arg-type]
                email_reading["effective_date"],
            )
        except ValueError:
            emailed = None
        if stated and emailed and stated != emailed:
            disagreement(
                "effective_date_differs",
                "The effective date",
                [(application, stated), (None, emailed)],
                "submission.effective_date",
            )

    if application and application.values.get("submission.prior_carrier"):
        carrier = application.values["submission.prior_carrier"]
        lines = application.values.get("submission.lines") or (email_reading or {}).get("lines")
        effective = application.values.get("submission.effective_date") or emailed
        current = _current_carriers(documents, lines, effective)
        if current and all(name_key(other) != name_key(carrier) for _, other in current):
            disagreement(
                "carrier_differs",
                "The current carrier",
                [(application, carrier), *current],
                "submission.prior_carrier",
            )

    # Premises on the application against the rows of the statement of values.
    if application:
        premises = {
            item.get("number", index + 1): item
            for index, item in application.items("locations").items()
        }
        for document in documents:
            if document.kind != DocumentType.STATEMENT_OF_VALUES:
                continue
            seen: set[Any] = set()
            for index, row in document.items("buildings").items():
                number = row.get("location_number", 1)
                listed = premises.get(number)
                if listed is None:
                    if premises and number not in seen:
                        # What a person confirms to end it: the first part the row gives.
                        part = next((p for p in ADDRESS_PARTS if row.get(p)), "street")
                        its = "street" if part == "street" else "address"
                        findings.append(
                            Finding(
                                "location_not_on_application",
                                "error",
                                f"{CROSS_DOCUMENT_PREFIX}Premises {number} is on "
                                f"{document.filename} but not on {application.filename}. "
                                f"Confirm or correct its {its}, or remove it under "
                                "Property exposures.",
                                [f"buildings[{index}].{part}"],
                                ("location", part, number),
                                {
                                    str(application.document_id): None,
                                    str(document.document_id): row.get(part),
                                },
                            )
                        )
                    seen.add(number)
                    continue
                for part in ADDRESS_PARTS:
                    here, there = row.get(part), listed.get(part)
                    if here and there and name_key(str(here)) != name_key(str(there)):
                        disagreement(
                            "address_differs",
                            f"The {part.replace('_', ' ')} of location {number}",
                            [(application, there), (document, here)],
                            f"buildings[{index}].{part}",
                            ("location", part, number),
                        )

    # Each loss run, by line of business: this one goes to the submission's attention too.
    for document in documents:
        if document.kind != DocumentType.LOSS_RUN:
            continue
        problem = _not_by_line(document.items("claims"), document.items("loss_periods"))
        if problem:
            message, said = f"{document.filename}: {problem}", {str(document.document_id): None}
            findings.append(Finding("loss_run_not_by_line", "error", message, said=said))
    return findings
