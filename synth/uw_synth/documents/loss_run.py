"""Loss runs. Every carrier lays these out differently, so there are four layouts:
a PDF table grouped by policy period, a PDF with one block per claim, a flat
spreadsheet, and a spreadsheet with a header block and terse headings."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from reportlab.pdfbase.pdfmetrics import stringWidth

from uw_synth.depth import EXPOSURE_ON_LOSS_RUN
from uw_synth.documents import formats as f
from uw_synth.documents.model import PDF, XLSX, Labels, LossRunLayout, RenderedDocument
from uw_synth.documents.pdf import MARGIN, REGULAR, PdfWriter, wrap
from uw_synth.models import LINE_ORDER, ExposurePeriod, Insured, Loss, LossPeriod, Submission

_CLAIM_FIELDS = (
    "claim_number",
    "policy_period_start",
    "policy_period_end",
    "line",
    "date_of_loss",
    "date_reported",
    "status",
    "description",
    "paid",
    "reserved",
)


def _periods(submission: Submission) -> list[tuple[date, date]]:
    """The policy periods the loss run covers, oldest first: the five years before the
    effective date, less any year no line's loss run was received for."""
    if submission.loss_periods:
        return sorted({(p.period_start, p.period_end) for p in submission.loss_periods})
    effective = submission.effective_date
    periods = []
    for back in range(5, 0, -1):
        start = date(effective.year - back, effective.month, min(effective.day, 28))
        periods.append((start, start.replace(year=start.year + 1)))
    return periods


def _covered(submission: Submission) -> list[tuple[int, LossPeriod]]:
    """Each line's covered period with its index in the schema (`loss_periods[i]`)."""
    order = list(LINE_ORDER)
    ordered = sorted(submission.loss_periods, key=lambda p: (p.period_start, order.index(p.line)))
    return list(enumerate(ordered))


def _exposures(submission: Submission) -> dict[tuple[str, date], list[ExposurePeriod]]:
    """A year's exposure by line and policy period, for a carrier whose loss runs print
    it; nothing for the others."""
    if submission.prior_carrier not in EXPOSURE_ON_LOSS_RUN:
        return {}
    found: dict[tuple[str, date], list[ExposurePeriod]] = {}
    for period in submission.exposure_periods:
        found.setdefault((period.line, period.period_start), []).append(period)
    return found


class _Numbered:
    """Numbers the earlier years a loss run prints, in the order it prints them."""

    def __init__(self) -> None:
        self.next = 0

    def take(self) -> str:
        key = f"exposure_periods[{self.next}]"
        self.next += 1
        return key


def _ordered(submission: Submission) -> list[Loss]:
    return sorted(submission.losses, key=lambda c: (c.policy_period_start, c.date_of_loss))


def render_loss_run(
    submission: Submission,
    insured: Insured,
    layout: LossRunLayout,
    valuation_date: date,
    filename: str,
    notice: str | None = None,
) -> RenderedDocument:
    claims = _ordered(submission)
    labels = Labels()
    if layout == "pdf_table":
        data = _pdf_table(submission, insured, claims, valuation_date, labels, notice)
    elif layout == "pdf_detail":
        data = _pdf_detail(submission, insured, claims, valuation_date, labels, notice)
    elif notice:
        raise ValueError("a notice is printed on PDF documents only; render this one as a PDF")
    else:
        data = _xlsx(
            submission, insured, claims, valuation_date, labels, block=layout == "xlsx_block"
        )
    return RenderedDocument(
        kind="loss_run",
        layout=layout,
        filename=filename,
        content_type=PDF if layout.startswith("pdf") else XLSX,
        data=data,
        labels=labels.items,
        submission_reference=submission.reference,
    )


def _totals(claims: list[Loss]) -> tuple[Decimal, Decimal]:
    return (
        sum((c.paid for c in claims), Decimal(0)),
        sum((c.reserved for c in claims), Decimal(0)),
    )


# -- PDF: one table, grouped by policy period ------------------------------------


def _pdf_table(
    submission: Submission,
    insured: Insured,
    claims: list[Loss],
    valued: date,
    labels: Labels,
    notice: str | None,
) -> bytes:
    carrier = submission.prior_carrier
    pdf = PdfWriter("Loss Run", wide=True, notice=notice)
    pdf.line(carrier, size=14, bold=True)
    labels.add("loss_run.carrier", carrier, carrier, page=pdf.page)
    pdf.line("Loss Run Report", size=11, bold=True)
    pdf.put(MARGIN, "Insured:", size=9)
    pdf.put(MARGIN + 50, insured.legal_name, size=9, bold=True)
    labels.add("loss_run.insured_name", insured.legal_name, insured.legal_name, page=pdf.page)
    text = f.date_us(valued)
    pdf.put(pdf.right - 60, "Valuation date:", size=9, right=True)
    pdf.put(pdf.right, text, size=9, bold=True, right=True)
    labels.add("loss_run.valuation_date", valued, text, page=pdf.page)
    pdf.down(18)

    left = [
        (0.0, "Claim number", "claim_number"),
        (86.0, "Line", "line"),
        (176.0, "Date of loss", "date_of_loss"),
        (238.0, "Reported", "date_reported"),
        (300.0, "Status", "status"),
        (352.0, "Description", "description"),
    ]
    right = [
        (pdf.right - 140, "Paid", "paid"),
        (pdf.right - 70, "Reserve", "reserved"),
        (pdf.right, "Incurred", None),
    ]

    def header() -> None:
        for x, heading, _ in left:
            pdf.put(MARGIN + x, heading, size=8, bold=True)
        for x, heading, _ in right:
            pdf.put(x, heading, size=8, bold=True, right=True)
        pdf.down(4)
        pdf.rule(gap=10)

    def amounts(paid: Decimal, reserved: Decimal, *, bold: bool = False) -> list[str]:
        texts = [f.money_cents(paid), f.money_cents(reserved), f.money_cents(paid + reserved)]
        for (x, _, _), text in zip(right, texts, strict=True):
            pdf.put(x, text, size=8, bold=bold, right=True)
        return texts

    header()
    index = 0
    exposures = _exposures(submission)
    numbered = _Numbered()
    for start, end in _periods(submission):
        lines_here = [(i, p) for i, p in _covered(submission) if p.period_start == start]
        covers = ", ".join(f.LINE_NAMES[p.line] for _, p in lines_here)
        valued_on = next((p.valuation_date for _, p in lines_here if p.valuation_date), None)
        valued_text = f.date_us(valued_on) if valued_on else ""
        # Lines too many for the row (five lines of business) wrap under the first, clear
        # of the valuation date at the right.
        room = pdf.right - MARGIN - 260
        if valued_on:
            room -= stringWidth(f"Valued as of {valued_text}", REGULAR, 8) + 12
        parts = wrap(f"Lines covered: {covers}", room, size=8)
        wrapped = len(parts) - 1
        if pdf.ensure(40 + 11 * wrapped):
            header()
        start_text, end_text = f.date_us(start), f.date_us(end)
        pdf.put(MARGIN, f"Policy period {start_text} to {end_text}", size=8.5, bold=True)
        if lines_here:
            for number, part in enumerate(parts):
                pdf.y -= 11 * number
                pdf.put(MARGIN + 260, part, size=8)
                pdf.y += 11 * number
            if valued_on:
                pdf.put(pdf.right, f"Valued as of {valued_text}", size=8, right=True)
            for i, period in lines_here:
                key = f"loss_periods[{i}]"
                labels.add(f"{key}.line", period.line, f.LINE_NAMES[period.line], page=pdf.page)
                labels.add(f"{key}.period_start", period.period_start, start_text, page=pdf.page)
                labels.add(f"{key}.period_end", period.period_end, end_text, page=pdf.page)
                if period.valuation_date:
                    labels.add(
                        f"{key}.valuation_date", period.valuation_date, valued_text, page=pdf.page
                    )
        pdf.down(13 + 11 * wrapped)
        for _, period in lines_here:
            for e in exposures.get((period.line, start), []):
                if pdf.ensure(13):
                    header()
                key = numbered.take()
                measure = f.MEASURE_NAMES[e.measure]
                amount = f.amount_text(e.measure, e.amount, f.money_cents)
                kind = f.PERIOD_KIND_NAMES[e.kind]
                pdf.put(MARGIN + 12, f"{f.LINE_NAMES[e.line]} exposure:", size=8)
                pdf.put(MARGIN + 160, measure, size=8)
                pdf.put(MARGIN + 280, amount, size=8)
                pdf.put(MARGIN + 400, kind, size=8)
                for name, value, text in (
                    ("line", e.line, f.LINE_NAMES[e.line]),
                    ("measure", e.measure, measure),
                    ("period_start", e.period_start, start_text),
                    ("period_end", e.period_end, end_text),
                    ("amount", e.amount, amount),
                    ("kind", e.kind, kind),
                ):
                    labels.add(f"{key}.{name}", value, text, page=pdf.page)
                pdf.down(13)
        period_claims = [c for c in claims if c.policy_period_start == start]
        if not period_claims:
            pdf.put(MARGIN + 12, "No claims reported for this period", size=8)
            pdf.down(13)
        for claim in period_claims:
            if pdf.ensure(13):
                header()
            texts = {
                "claim_number": claim.claim_number,
                "line": f.LINE_NAMES[claim.line],
                "date_of_loss": f.date_us(claim.date_of_loss),
                "date_reported": f.date_us(claim.date_reported),
                "status": f.STATUS_NAMES[claim.status],
                "description": claim.description,
            }
            for x, _, name in left:
                pdf.put(MARGIN + x, texts[name], size=8)
                labels.add(
                    f"claims[{index}].{name}", getattr(claim, name), texts[name], page=pdf.page
                )
            paid_text, reserved_text, _ = amounts(claim.paid, claim.reserved)
            labels.add(f"claims[{index}].paid", claim.paid, paid_text, page=pdf.page)
            labels.add(f"claims[{index}].reserved", claim.reserved, reserved_text, page=pdf.page)
            # The period is printed once, in the group heading above the claim.
            labels.add(f"claims[{index}].policy_period_start", start, start_text, page=pdf.page)
            labels.add(f"claims[{index}].policy_period_end", end, end_text, page=pdf.page)
            index += 1
            pdf.down(13)
        if period_claims:
            pdf.put(MARGIN + 352, "Period total", size=8, bold=True)
            amounts(*_totals(period_claims), bold=True)
            pdf.down(15)
    pdf.ensure(40)
    pdf.rule(gap=12)
    paid, reserved = _totals(claims)
    count_text = str(len(claims))
    pdf.put(MARGIN, "Total number of claims:", size=9, bold=True)
    pdf.put(MARGIN + 120, count_text, size=9, bold=True)
    labels.add("loss_run.claim_count", len(claims), count_text, page=pdf.page)
    pdf.put(MARGIN + 352, "Grand total", size=9, bold=True)
    totals = amounts(paid, reserved, bold=True)
    labels.add("loss_run.total_paid", paid, totals[0], page=pdf.page)
    labels.add("loss_run.total_reserved", reserved, totals[1], page=pdf.page)
    labels.add("loss_run.total_incurred", paid + reserved, totals[2], page=pdf.page)
    return pdf.finish()


# -- PDF: one block per claim ----------------------------------------------------


def _pdf_detail(
    submission: Submission,
    insured: Insured,
    claims: list[Loss],
    valued: date,
    labels: Labels,
    notice: str | None,
) -> bytes:
    carrier = submission.prior_carrier
    pdf = PdfWriter("Claims Experience", notice=notice)

    def pair(x: float, caption: str, text: str, field: str | None, value: Any) -> None:
        pdf.put(x, caption, size=8)
        pdf.put(x + 82, text, size=8.5, bold=True)
        if field:
            labels.add(field, value, text, page=pdf.page)

    pdf.line("CLAIMS EXPERIENCE REPORT", size=13, bold=True)
    pair(MARGIN, "Issuing company", carrier, "loss_run.carrier", carrier)
    pdf.down(13)
    pair(MARGIN, "Policyholder", insured.legal_name, "loss_run.insured_name", insured.legal_name)
    pdf.down(13)
    pair(MARGIN, "Losses valued as of", f.date_long(valued), "loss_run.valuation_date", valued)
    pdf.down(13)
    periods = _periods(submission)
    pdf.line(
        f"Experience period: {f.date_long(periods[0][0])} through {f.date_long(periods[-1][1])}",
        size=8,
    )
    pdf.down(4)
    # The policies the report covers, by line, whether or not they had claims.
    covered = _covered(submission)
    exposures = _exposures(submission)
    numbered = _Numbered()
    if covered:
        pdf.line("POLICIES COVERED", size=9, bold=True)
        for i, period in covered:
            pdf.ensure(26)
            key = f"loss_periods[{i}]"
            code = f.LINE_CODES[period.line]
            start_text, end_text = f.date_iso(period.period_start), f.date_iso(period.period_end)
            pair(MARGIN, "Coverage", code, f"{key}.line", period.line)
            pair(MARGIN + 180, "Term from", start_text, f"{key}.period_start", period.period_start)
            pair(MARGIN + 360, "Term to", end_text, f"{key}.period_end", period.period_end)
            pdf.down(13)
            if period.valuation_date:
                pair(
                    MARGIN + 180,
                    "Valued as of",
                    f.date_iso(period.valuation_date),
                    f"{key}.valuation_date",
                    period.valuation_date,
                )
                pdf.down(13)
            for e in exposures.get((period.line, period.period_start), []):
                pdf.ensure(13)
                exposure = numbered.take()
                measure = f.MEASURE_NAMES[e.measure]
                amount = f.amount_text(e.measure, e.amount, f.money_dollar)
                kind = f.PERIOD_KIND_NAMES[e.kind].upper()
                pair(MARGIN, "Exposure basis", measure, f"{exposure}.measure", e.measure)
                pair(MARGIN + 180, "Exposure", amount, f"{exposure}.amount", e.amount)
                pair(MARGIN + 360, "Basis", kind, f"{exposure}.kind", e.kind)
                # The policy it belongs to is the one printed just above.
                labels.add(f"{exposure}.line", e.line, code, page=pdf.page)
                labels.add(f"{exposure}.period_start", e.period_start, start_text, page=pdf.page)
                labels.add(f"{exposure}.period_end", e.period_end, end_text, page=pdf.page)
                pdf.down(13)
    pdf.rule(gap=12)
    if not claims:
        pdf.line("No claims have been reported during the experience period.", size=9)
    for index, claim in enumerate(claims):
        pdf.ensure(84)
        key = f"claims[{index}]"
        pair(MARGIN, "Claim no.", claim.claim_number, f"{key}.claim_number", claim.claim_number)
        pair(
            MARGIN + 270, "Claim status", f.STATUS_CAPS[claim.status], f"{key}.status", claim.status
        )
        pdf.down(13)
        pair(MARGIN, "Coverage", f.LINE_CODES[claim.line], f"{key}.line", claim.line)
        pair(
            MARGIN + 270,
            "Policy term from",
            f.date_iso(claim.policy_period_start),
            f"{key}.policy_period_start",
            claim.policy_period_start,
        )
        pdf.down(13)
        pair(
            MARGIN,
            "Occurrence date",
            f.date_iso(claim.date_of_loss),
            f"{key}.date_of_loss",
            claim.date_of_loss,
        )
        pair(
            MARGIN + 270,
            "Policy term to",
            f.date_iso(claim.policy_period_end),
            f"{key}.policy_period_end",
            claim.policy_period_end,
        )
        pdf.down(13)
        pair(
            MARGIN,
            "Notice received",
            f.date_iso(claim.date_reported),
            f"{key}.date_reported",
            claim.date_reported,
        )
        pdf.down(13)
        pair(MARGIN, "Cause of loss", claim.description, f"{key}.description", claim.description)
        pdf.down(13)
        pair(MARGIN, "Net paid", f.money_dollar(claim.paid), f"{key}.paid", claim.paid)
        pair(
            MARGIN + 180,
            "Outstanding",
            f.money_dollar(claim.reserved),
            f"{key}.reserved",
            claim.reserved,
        )
        pair(
            MARGIN + 360, "Total incurred", f.money_dollar(claim.paid + claim.reserved), None, None
        )
        pdf.down(8)
        pdf.rule(gap=12)
    pdf.ensure(60)
    paid, reserved = _totals(claims)
    pdf.line("SUMMARY", size=10, bold=True)
    pair(MARGIN, "Claim count", str(len(claims)), "loss_run.claim_count", len(claims))
    pdf.down(13)
    pair(MARGIN, "Net paid", f.money_dollar(paid), "loss_run.total_paid", paid)
    pair(MARGIN + 180, "Outstanding", f.money_dollar(reserved), "loss_run.total_reserved", reserved)
    pair(
        MARGIN + 360,
        "Total incurred",
        f.money_dollar(paid + reserved),
        "loss_run.total_incurred",
        paid + reserved,
    )
    return pdf.finish()


# -- spreadsheets ----------------------------------------------------------------

_HEADINGS: dict[bool, dict[str, str]] = {
    False: {  # flat
        "claim_number": "Claim Number",
        "policy_period_start": "Policy Effective",
        "policy_period_end": "Policy Expiration",
        "line": "Line of Business",
        "date_of_loss": "Date of Loss",
        "date_reported": "Date Reported",
        "status": "Status",
        "description": "Description of Loss",
        "paid": "Paid",
        "reserved": "Reserve",
        "incurred": "Incurred",
    },
    True: {  # block
        "claim_number": "Clm No",
        "policy_period_start": "Eff Dt",
        "policy_period_end": "Exp Dt",
        "line": "Cov",
        "date_of_loss": "DOL",
        "date_reported": "Rptd",
        "status": "Stat",
        "description": "Loss Description",
        "paid": "Total Paid",
        "reserved": "O/S Reserve",
        "incurred": "Total Incurred",
    },
}


def _xlsx(
    submission: Submission,
    insured: Insured,
    claims: list[Loss],
    valued: date,
    labels: Labels,
    *,
    block: bool,
) -> bytes:
    carrier = submission.prior_carrier
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Loss Detail" if block else "Claims"
    bold = Font(bold=True)
    headings = _HEADINGS[block]
    columns = [*_CLAIM_FIELDS, "incurred"]
    day: Callable[[date], Any] = f.date_us if block else (lambda value: value)
    status = f.STATUS_LETTERS if block else f.STATUS_NAMES
    line = f.LINE_CODES if block else f.LINE_NAMES

    def at(target_sheet: str, ref: str) -> str:
        return f"{target_sheet}!{ref}"

    if block:
        sheet["A1"] = "LOSS RUN"
        sheet["A1"].font = bold
        sheet["A2"], sheet["B2"] = "Carrier:", carrier
        sheet["A3"], sheet["B3"] = "Insured:", insured.legal_name
        sheet["A4"], sheet["B4"] = "Valued as of:", f.date_us(valued)
        labels.add("loss_run.carrier", carrier, carrier, cell=at(sheet.title, "B2"))
        labels.add(
            "loss_run.insured_name",
            insured.legal_name,
            insured.legal_name,
            cell=at(sheet.title, "B3"),
        )
        labels.add("loss_run.valuation_date", valued, f.date_us(valued), cell=at(sheet.title, "B4"))
        header_row = 6
    else:
        info = workbook.create_sheet("Report Info")
        info["A1"], info["B1"] = "Insurance company", carrier
        info["A2"], info["B2"] = "Named insured", insured.legal_name
        info["A3"], info["B3"] = "Valuation date", valued
        info["B3"].number_format = "yyyy-mm-dd"
        info.column_dimensions["A"].width = 22
        info.column_dimensions["B"].width = 40
        labels.add("loss_run.carrier", carrier, carrier, cell=at("Report Info", "B1"))
        labels.add(
            "loss_run.insured_name",
            insured.legal_name,
            insured.legal_name,
            cell=at("Report Info", "B2"),
        )
        labels.add(
            "loss_run.valuation_date", valued, valued.isoformat(), cell=at("Report Info", "B3")
        )
        header_row = 1

    for column, name in enumerate(columns, start=1):
        sheet.cell(row=header_row, column=column, value=headings[name]).font = bold
        sheet.column_dimensions[get_column_letter(column)].width = (
            36 if name == "description" else 16
        )

    for index, claim in enumerate(claims):
        number = header_row + 1 + index
        for column, name in enumerate(_CLAIM_FIELDS, start=1):
            value = getattr(claim, name)
            written: Any
            if isinstance(value, date):
                written = day(value)
            elif name == "status":
                written = status[value]
            elif name == "line":
                written = line[value]
            elif isinstance(value, Decimal):
                written = float(value)
            else:
                written = value
            target = sheet.cell(row=number, column=column, value=written)
            if isinstance(written, date):
                target.number_format = "mm/dd/yyyy"
            if isinstance(value, Decimal):
                target.number_format = "#,##0.00"
            text = (
                written.isoformat()
                if isinstance(written, date)
                else f"{value:.2f}"
                if isinstance(value, Decimal)
                else str(written)
            )
            labels.add(
                f"claims[{index}].{name}",
                value,
                text,
                cell=at(sheet.title, f"{get_column_letter(column)}{number}"),
            )
        incurred = sheet.cell(
            row=number, column=len(columns), value=float(claim.paid + claim.reserved)
        )
        incurred.number_format = "#,##0.00"

    if not claims:
        sheet.cell(row=header_row + 1, column=1, value="No claims reported")
    total_row = header_row + max(len(claims), 1) + (2 if block else 1)
    paid, reserved = _totals(claims)
    sheet.cell(row=total_row, column=1, value="GRAND TOTAL" if block else "Totals").font = bold
    for name, amount, field in [
        ("paid", paid, "loss_run.total_paid"),
        ("reserved", reserved, "loss_run.total_reserved"),
        ("incurred", paid + reserved, "loss_run.total_incurred"),
    ]:
        column = columns.index(name) + 1
        target = sheet.cell(row=total_row, column=column, value=float(amount))
        target.number_format = "#,##0.00"
        target.font = bold
        labels.add(
            field,
            amount,
            f"{amount:.2f}",
            cell=at(sheet.title, f"{get_column_letter(column)}{total_row}"),
        )
    return f.workbook_bytes(workbook, valued)
