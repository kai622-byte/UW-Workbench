"""The two schedules of generator 0.6.0: of named insureds, and of vehicles. Each comes as
a PDF or a spreadsheet, in our own layout."""

from __future__ import annotations

from datetime import date
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from uw_synth.documents import formats as f
from uw_synth.documents.model import PDF, XLSX, Labels, RenderedDocument, ScheduleFormat
from uw_synth.documents.pdf import MARGIN, PdfWriter
from uw_synth.models import Insured, NamedInsured, Submission, Vehicle

# (field, heading in the PDF, heading in the spreadsheet). The order is the column order.
_NAMED_COLUMNS: list[tuple[str, str, str]] = [
    ("name", "Named insured", "Named Insured"),
    ("relation", "Relation", "Relationship"),
    ("state", "State", "State"),
    ("tax_id", "FEIN", "FEIN"),
    ("operations", "Operations", "Operations"),
]
_VEHICLE_COLUMNS: list[tuple[str, str, str]] = [
    ("model_year", "Year", "Model Year"),
    ("make", "Make", "Make"),
    ("model", "Model", "Model"),
    ("vin", "Vehicle identification number", "VIN"),
    ("vehicle_type", "Type", "Vehicle Type"),
    ("truck_size", "Size", "Size Class"),
    ("unit", "Unit", "Truck/Tractor/Trailer"),
]
# Spreadsheet headings and the field each column holds, for the answer-key stand-in.
SHEET_HEADINGS: dict[str, str] = {
    heading: name for name, _, heading in [*_NAMED_COLUMNS, *_VEHICLE_COLUMNS]
}


def _named_text(person: NamedInsured, name: str) -> tuple[Any, str]:
    value = getattr(person, name)
    if value is None:
        return None, ""
    if name == "relation":
        return value, f.RELATION_NAMES[value]
    return value, str(value)


def _vehicle_text(vehicle: Vehicle, name: str) -> tuple[Any, str]:
    value = getattr(vehicle, name)
    if value is None:
        return None, ""
    names = {
        "vehicle_type": f.VEHICLE_TYPE_NAMES,
        "truck_size": f.TRUCK_SIZE_NAMES,
        "unit": f.UNIT_NAMES,
    }
    if name in names:
        return value, names[name][value]
    return value, str(value)


def render_named_insured_schedule(
    submission: Submission,
    insured: Insured,
    layout: ScheduleFormat,
    as_of: date,
    filename: str,
    notice: str | None = None,
) -> RenderedDocument:
    """Every organisation the submission asks to cover, the first named insured first."""
    labels = Labels()
    people = submission.named_insureds
    if notice and layout != "pdf":
        raise ValueError("a notice is printed on PDF documents only; render this one as a PDF")
    if layout == "pdf":
        pdf = PdfWriter("Schedule of Named Insureds", notice=notice)
        pdf.line("Schedule of Named Insureds", size=14, bold=True)
        pdf.line(f"First named insured: {insured.legal_name}", size=9)
        pdf.line(f"Prepared {f.date_long(as_of)}", size=8)
        pdf.down(6)
        x = [0.0, 240.0, 320.0, 350.0]

        def header() -> None:
            for offset, (_, heading, _) in zip(x, _NAMED_COLUMNS[:4], strict=True):
                pdf.put(MARGIN + offset, heading, size=8, bold=True)
            pdf.down(4)
            pdf.rule(gap=10)

        header()
        for index, person in enumerate(people):
            if pdf.ensure(28):
                header()
            for offset, (name, _, _) in zip(x, _NAMED_COLUMNS[:4], strict=True):
                value, text = _named_text(person, name)
                if not text:
                    continue
                pdf.put(MARGIN + offset, text, size=8)
                labels.add(f"named_insureds[{index}].{name}", value, text, page=pdf.page)
            pdf.down(11)
            notes = [person.operations or "", person.relation_note or ""]
            if any(notes):
                if person.operations:
                    labels.add(
                        f"named_insureds[{index}].operations",
                        person.operations,
                        person.operations,
                        page=pdf.page,
                    )
                pdf.put(MARGIN + 12, "; ".join(n for n in notes if n), size=7.5)
                pdf.down(14)
        data = pdf.finish()
        content_type = PDF
    else:
        workbook = Workbook()
        sheet = workbook.active
        assert sheet is not None
        sheet.title = "Named Insureds"
        bold = Font(bold=True)
        sheet["A1"] = "SCHEDULE OF NAMED INSUREDS"
        sheet["A1"].font = bold
        sheet["A2"], sheet["B2"] = "First named insured:", insured.legal_name
        header_row = 4
        headings = ["No.", *[heading for _, _, heading in _NAMED_COLUMNS], "Notes"]
        for column, heading in enumerate(headings, start=1):
            sheet.cell(row=header_row, column=column, value=heading).font = bold
            sheet.column_dimensions[get_column_letter(column)].width = 18 if column > 1 else 6
        for index, person in enumerate(people):
            number = header_row + 1 + index
            sheet.cell(row=number, column=1, value=index + 1)
            for column, (name, _, _) in enumerate(_NAMED_COLUMNS, start=2):
                value, text = _named_text(person, name)
                if not text:
                    continue
                sheet.cell(row=number, column=column, value=text)
                labels.add(
                    f"named_insureds[{index}].{name}",
                    value,
                    text,
                    cell=f"{sheet.title}!{get_column_letter(column)}{number}",
                )
            if person.relation_note:
                sheet.cell(row=number, column=len(headings), value=person.relation_note)
        data = f.workbook_bytes(workbook, as_of)
        content_type = XLSX
    return RenderedDocument(
        kind="named_insured_schedule",
        layout=layout,
        filename=filename,
        content_type=content_type,
        data=data,
        labels=labels.items,
        submission_reference=submission.reference,
    )


def render_vehicle_schedule(
    submission: Submission,
    insured: Insured,
    layout: ScheduleFormat,
    as_of: date,
    filename: str,
    notice: str | None = None,
) -> RenderedDocument:
    """The vehicles the submission lists, one row each."""
    labels = Labels()
    vehicles = submission.vehicles
    if notice and layout != "pdf":
        raise ValueError("a notice is printed on PDF documents only; render this one as a PDF")
    if layout == "pdf":
        pdf = PdfWriter("Schedule of Vehicles", wide=True, notice=notice)
        pdf.line("Schedule of Vehicles", size=14, bold=True)
        pdf.line(f"Named insured: {insured.legal_name}", size=9)
        pdf.line(f"Prepared {f.date_long(as_of)}", size=8)
        pdf.down(6)
        x = [0.0, 28.0, 62.0, 150.0, 250.0, 370.0, 510.0, 580.0]

        def header() -> None:
            pdf.put(MARGIN, "No.", size=8, bold=True)
            for offset, (_, heading, _) in zip(x[1:], _VEHICLE_COLUMNS, strict=True):
                pdf.put(MARGIN + offset, heading, size=8, bold=True)
            pdf.down(4)
            pdf.rule(gap=10)

        header()
        for index, vehicle in enumerate(vehicles):
            if pdf.ensure(13):
                header()
            pdf.put(MARGIN, str(index + 1), size=8)
            for offset, (name, _, _) in zip(x[1:], _VEHICLE_COLUMNS, strict=True):
                value, text = _vehicle_text(vehicle, name)
                if not text:
                    continue
                pdf.put(MARGIN + offset, text, size=8)
                labels.add(f"vehicle_list[{index}].{name}", value, text, page=pdf.page)
            pdf.down(12)
        pdf.down(6)
        pdf.line(f"Vehicles listed: {len(vehicles)}", size=8)
        data = pdf.finish()
        content_type = PDF
    else:
        workbook = Workbook()
        sheet = workbook.active
        assert sheet is not None
        sheet.title = "Vehicles"
        bold = Font(bold=True)
        headings = ["Unit No.", *[heading for _, _, heading in _VEHICLE_COLUMNS]]
        for column, heading in enumerate(headings, start=1):
            sheet.cell(row=1, column=column, value=heading).font = bold
            sheet.column_dimensions[get_column_letter(column)].width = 22 if column > 1 else 9
        for index, vehicle in enumerate(vehicles):
            number = 2 + index
            sheet.cell(row=number, column=1, value=index + 1)
            for column, (name, _, _) in enumerate(_VEHICLE_COLUMNS, start=2):
                value, text = _vehicle_text(vehicle, name)
                if not text:
                    continue
                written: Any = value if name == "model_year" else text
                sheet.cell(row=number, column=column, value=written)
                labels.add(
                    f"vehicle_list[{index}].{name}",
                    value,
                    text,
                    cell=f"{sheet.title}!{get_column_letter(column)}{number}",
                )
        data = f.workbook_bytes(workbook, as_of)
        content_type = XLSX
    return RenderedDocument(
        kind="vehicle_schedule",
        layout=layout,
        filename=filename,
        content_type=content_type,
        data=data,
        labels=labels.items,
        submission_reference=submission.reference,
    )
