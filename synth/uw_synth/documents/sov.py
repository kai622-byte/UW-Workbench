"""The statement of values: one row per building. A PDF and two spreadsheet layouts."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from uw_synth.documents import formats as f
from uw_synth.documents.model import PDF, XLSX, Labels, RenderedDocument, SovFormat
from uw_synth.documents.pdf import MARGIN, PdfWriter
from uw_synth.models import Insured, Submission

# (field name, heading in each layout). The order is the column order.
_COLUMNS: list[tuple[str, str, str, str]] = [
    # field, pdf heading, simple spreadsheet, titled spreadsheet
    ("location_number", "Loc", "Location", "Loc No."),
    ("building_number", "Bldg", "Building", "Bldg No."),
    ("street", "Street address", "Address", "Street"),
    ("city", "City", "City", "Town"),
    ("state", "ST", "State", "St"),
    ("postal_code", "ZIP", "Zip Code", "Zip"),
    ("occupancy", "Occupancy", "Occupancy", "Use of premises"),
    ("construction_type", "Construction", "Construction", "Const. class"),
    ("year_built", "Built", "Year Built", "Yr blt"),
    ("roof_year", "Roof", "Roof Year", "Roof updated"),
    ("stories", "Stories", "Stories", "No. of floors"),
    ("square_feet", "Sq ft", "Square Feet", "Area (SF)"),
    ("protection_class", "PC", "Protection Class", "Prot. cl."),
    ("sprinklered", "Sprinklers", "Sprinklered", "Auto sprinklers (Y/N)"),
    ("building_value", "Building", "Building Value", "Real property"),
    ("contents_value", "Contents", "Contents Value", "Business personal property"),
    ("business_income_value", "Bus. income", "Business Income", "BI / extra expense"),
]
_PDF_X: list[float] = [0, 20, 42, 110, 162, 180, 212, 316, 396, 418, 440, 464, 494, 512]
_MONEY = {"building_value", "contents_value", "business_income_value"}
# The columns before the three values; the values follow, then (in a spreadsheet) the row's
# total insured value.
_LEFT = len(_PDF_X)
_FIRST_MONEY = _LEFT + 1  # spreadsheet column number of the building value
_TIV_COLUMN = len(_COLUMNS) + 1


def _rows(submission: Submission) -> list[dict[str, Any]]:
    rows = []
    for location in submission.locations:
        for building in location.buildings:
            rows.append(
                {
                    "location_number": location.number,
                    "building_number": building.number,
                    **location.address.model_dump(exclude={"county"}),
                    **building.model_dump(exclude={"number", "description"}),
                }
            )
    return rows


def _total(rows: list[dict[str, Any]]) -> Decimal:
    return sum((row[name] for row in rows for name in _MONEY), Decimal(0))


def render_statement_of_values(
    submission: Submission,
    insured: Insured,
    layout: SovFormat,
    as_of: date,
    filename: str,
    notice: str | None = None,
) -> RenderedDocument:
    rows = _rows(submission)
    labels = Labels()
    if notice and layout != "pdf":
        raise ValueError("a notice is printed on PDF documents only; render this one as a PDF")
    if layout == "pdf":
        data = _pdf(rows, insured, as_of, labels, notice)
        content_type = PDF
    else:
        data = _xlsx(rows, insured, as_of, labels, titled=layout == "xlsx_titled")
        content_type = XLSX
    return RenderedDocument(
        kind="statement_of_values",
        layout=layout,
        filename=filename,
        content_type=content_type,
        data=data,
        labels=labels.items,
        submission_reference=submission.reference,
    )


def _pdf(
    rows: list[dict[str, Any]], insured: Insured, as_of: date, labels: Labels, notice: str | None
) -> bytes:
    pdf = PdfWriter("Statement of Values", wide=True, notice=notice)
    pdf.line("Statement of Values", size=14, bold=True)
    pdf.put(MARGIN, "Named insured:", size=9)
    pdf.put(MARGIN + 80, insured.legal_name, size=9, bold=True)
    labels.add("sov.insured_name", insured.legal_name, insured.legal_name, page=pdf.page)
    pdf.down(13)
    pdf.line(f"Values as of {f.date_long(as_of)}. All values in US dollars.", size=9)
    pdf.down(6)
    money_right = [pdf.right - 116, pdf.right - 58, pdf.right]

    def header() -> None:
        for (_, heading, _, _), x in zip(_COLUMNS[:_LEFT], _PDF_X, strict=True):
            pdf.put(MARGIN + x, heading, size=6.5, bold=True)
        for (_, heading, _, _), mx in zip(_COLUMNS[_LEFT:], money_right, strict=True):
            pdf.put(mx, heading, size=6.5, bold=True, right=True)
        pdf.down(4)
        pdf.rule(gap=10)

    header()
    for index, row in enumerate(rows):
        if pdf.ensure(12):
            header()
        for (name, _, _, _), x in zip(_COLUMNS[:_LEFT], _PDF_X, strict=True):
            value = row[name]
            if value is None:
                continue  # not given: left blank
            if name == "construction_type":
                text = f.CONSTRUCTION_NAMES[value]
            elif name == "sprinklered":
                text = "Yes" if value else "No"
            elif name == "square_feet":
                text = f"{value:,}"
            else:
                text = str(value)
            pdf.put(MARGIN + x, text, size=6.5)
            labels.add(f"buildings[{index}].{name}", value, text, page=pdf.page)
        for (name, _, _, _), mx in zip(_COLUMNS[_LEFT:], money_right, strict=True):
            text = f.money_dollar(row[name])
            pdf.put(mx, text, size=6.5, right=True)
            labels.add(f"buildings[{index}].{name}", row[name], text, page=pdf.page)
        pdf.down(12)
    pdf.ensure(30)
    pdf.down(4)
    pdf.rule(gap=10)
    total = _total(rows)
    text = f.money_dollar(total)
    pdf.put(pdf.right - 150, "Total insured value", size=9, bold=True, right=True)
    pdf.put(pdf.right, text, size=9, bold=True, right=True)
    labels.add("sov.total_insured_value", total, text, page=pdf.page)
    return pdf.finish()


def _xlsx(
    rows: list[dict[str, Any]], insured: Insured, as_of: date, labels: Labels, *, titled: bool
) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Schedule" if titled else "SOV"
    bold = Font(bold=True)

    def cell(ref: str) -> str:
        return f"{sheet.title}!{ref}"

    if titled:
        sheet["A1"] = "PROPERTY SCHEDULE / STATEMENT OF VALUES"
        sheet["A1"].font = bold
        sheet["A2"] = "Insured:"
        sheet["B2"] = insured.legal_name
        labels.add("sov.insured_name", insured.legal_name, insured.legal_name, cell=cell("B2"))
        sheet["A3"] = "Prepared:"
        sheet["B3"] = f.date_us(as_of)
        header_row = 5
    else:
        header_row = 1
    heading_index = 3 if titled else 2
    for column, spec in enumerate(_COLUMNS, start=1):
        heading = sheet.cell(row=header_row, column=column, value=spec[heading_index])
        heading.font = bold
        sheet.column_dimensions[get_column_letter(column)].width = max(12, len(spec[0]) + 2)

    for index, row in enumerate(rows):
        number = header_row + 1 + index
        for column, (name, _, _, _) in enumerate(_COLUMNS, start=1):
            value = row[name]
            if value is None:
                continue  # not given: left blank
            written: Any = value
            if name == "construction_type":
                written = (f.CONSTRUCTION_CODES if titled else f.CONSTRUCTION_NAMES)[value]
            elif name == "sprinklered":
                written = ("Y" if value else "N") if titled else ("Yes" if value else "No")
            elif name in _MONEY:
                written = int(value)
            elif name == "postal_code" and titled:
                written = value  # kept as text so a leading zero survives
            target = sheet.cell(row=number, column=column, value=written)
            if name in _MONEY:
                target.number_format = "#,##0"
            labels.add(
                f"buildings[{index}].{name}",
                value,
                str(written),
                cell=cell(f"{get_column_letter(column)}{number}"),
            )
    total_row = header_row + 1 + len(rows) + (1 if titled else 0)
    total = _total(rows)
    sheet.cell(
        row=total_row, column=1, value="TOTAL INSURED VALUE" if titled else "Total"
    ).font = bold
    first = header_row + 1
    last = header_row + len(rows)
    for offset, name in enumerate(["building_value", "contents_value", "business_income_value"]):
        column = _FIRST_MONEY + offset
        subtotal = sum((row[name] for row in rows), Decimal(0))
        target = sheet.cell(row=total_row, column=column, value=int(subtotal))
        target.number_format = "#,##0"
        target.font = bold
    grand = sheet.cell(row=total_row, column=_TIV_COLUMN, value=int(total))
    grand.number_format = "#,##0"
    grand.font = bold
    sheet.cell(
        row=header_row, column=_TIV_COLUMN, value="Total TIV" if titled else "TIV"
    ).font = bold
    for number in range(first, last + 1):
        row_total = sum((rows[number - first][name] for name in _MONEY), Decimal(0))
        sheet.cell(row=number, column=_TIV_COLUMN, value=int(row_total)).number_format = "#,##0"
    tiv = get_column_letter(_TIV_COLUMN)
    labels.add("sov.total_insured_value", total, str(int(total)), cell=cell(f"{tiv}{total_row}"))
    return f.workbook_bytes(workbook, as_of)
