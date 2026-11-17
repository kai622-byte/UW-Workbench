"""The application, in our own layout. Two styles, so extraction is not tuned to one."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

from uw_synth.documents import formats as f
from uw_synth.documents.model import (
    PDF,
    ApplicationStyle,
    Labels,
    RenderedDocument,
)
from uw_synth.documents.pdf import MARGIN, PdfWriter
from uw_synth.models import Broker, Insured, Producer, Submission

# (caption, field path or None, value, text as printed)
Row = tuple[str, str | None, Any, str]

_CAPTIONS: dict[ApplicationStyle, dict[str, str]] = {
    "plain": {
        "title": "Commercial Insurance Application",
        "applicant": "Applicant",
        "legal_name": "Legal name",
        "dba": "Doing business as",
        "tax_id": "Federal tax ID",
        "street": "Mailing address",
        "city": "City",
        "state": "State",
        "postal_code": "ZIP",
        "industry_description": "Nature of business",
        "industry_code": "NAICS code",
        "sic_code": "SIC code",
        "year_established": "Year established",
        "annual_revenue": "Annual revenue",
        "annual_payroll": "Annual payroll",
        "employees": "Number of employees",
        "coverage": "Coverage requested",
        "lines": "Lines of business",
        "effective_date": "Proposed effective date",
        "expiration_date": "Proposed expiration date",
        "prior_carrier": "Current carrier",
        "property.deductible": "Property deductible",
        "property.valuation": "Property valuation",
        "gl.each_occurrence": "Liability limit, each occurrence",
        "gl.general_aggregate": "General aggregate",
        "gl.products_aggregate": "Products and completed operations aggregate",
        "gl.deductible": "Liability deductible",
        "gl.governing_state": "Liability: state of operations",
        "property.governing_state": "Property: state of operations",
        "excess.limit": "Excess limit requested",
        "excess.governing_state": "Excess: state of operations",
        "premises": "Premises",
        "classes": "Liability classifications",
    },
    "boxed": {
        "title": "Application for Commercial Insurance",
        "applicant": "Section 1. Named insured",
        "legal_name": "NAMED INSURED",
        "dba": "TRADE NAME (DBA)",
        "tax_id": "FEIN",
        "street": "STREET",
        "city": "CITY",
        "state": "ST",
        "postal_code": "POSTAL CODE",
        "industry_description": "DESCRIPTION OF OPERATIONS",
        "industry_code": "NAICS",
        "sic_code": "SIC",
        "year_established": "IN BUSINESS SINCE",
        "annual_revenue": "GROSS ANNUAL SALES",
        "annual_payroll": "TOTAL ANNUAL PAYROLL",
        "employees": "EMPLOYEES",
        "coverage": "Section 2. Coverage",
        "lines": "COVERAGE APPLIED FOR",
        "effective_date": "POLICY PERIOD FROM",
        "expiration_date": "POLICY PERIOD TO",
        "prior_carrier": "EXPIRING CARRIER",
        "property.deductible": "PROPERTY DEDUCTIBLE",
        "property.valuation": "VALUATION BASIS",
        "gl.each_occurrence": "EACH OCCURRENCE LIMIT",
        "gl.general_aggregate": "GENERAL AGGREGATE LIMIT",
        "gl.products_aggregate": "PRODUCTS-COMPLETED OPS AGGREGATE",
        "gl.deductible": "LIABILITY DEDUCTIBLE",
        "gl.governing_state": "GL GOVERNING STATE",
        "property.governing_state": "PROPERTY GOVERNING STATE",
        "excess.limit": "EXCESS / UMBRELLA LIMIT",
        "excess.governing_state": "EXCESS GOVERNING STATE",
        "premises": "Section 3. Schedule of premises",
        "classes": "Section 4. Liability classifications",
    },
}


def render_application(
    submission: Submission,
    insured: Insured,
    broker: Broker,
    producer: Producer,
    style: ApplicationStyle,
    filename: str,
) -> RenderedDocument:
    caption = _CAPTIONS[style]
    money: Callable[[Decimal], str] = f.money_dollar if style == "plain" else f.money_cents
    day: Callable[[date], str] = f.date_long if style == "plain" else f.date_us
    labels = Labels()
    pdf = PdfWriter(caption["title"])

    def row(key: str, field: str | None, value: Any, text: str) -> Row:
        return (caption[key], field, value, text)

    address = insured.mailing_address
    applicant: list[Row] = [
        row("legal_name", "insured.legal_name", insured.legal_name, insured.legal_name),
        row("dba", "insured.dba" if insured.dba else None, insured.dba, insured.dba or "None"),
        row("tax_id", "insured.tax_id", insured.tax_id, insured.tax_id),
        row("street", "insured.street", address.street, address.street),
        row("city", "insured.city", address.city, address.city),
        row("state", "insured.state", address.state, address.state),
        row("postal_code", "insured.postal_code", address.postal_code, address.postal_code),
        row(
            "industry_description",
            "insured.industry_description",
            insured.industry_description,
            insured.industry_description,
        ),
        row("industry_code", "insured.industry_code", insured.industry_code, insured.industry_code),
        row(
            "sic_code",
            "insured.sic_code" if insured.sic_code else None,
            insured.sic_code,
            insured.sic_code or "Not given",
        ),
        row(
            "year_established",
            "insured.year_established",
            insured.year_established,
            str(insured.year_established),
        ),
        row(
            "annual_revenue",
            "insured.annual_revenue",
            insured.annual_revenue,
            money(insured.annual_revenue),
        ),
        row(
            "annual_payroll",
            "insured.annual_payroll",
            insured.annual_payroll,
            money(insured.annual_payroll),
        ),
        row("employees", "insured.employees", insured.employees, str(insured.employees)),
    ]
    cover = submission.requested_coverage
    coverage: list[Row] = [
        row(
            "lines",
            "submission.lines",
            list(submission.lines),
            ", ".join(f.LINE_NAMES[line] for line in submission.lines),
        ),
        row(
            "effective_date",
            "submission.effective_date",
            submission.effective_date,
            day(submission.effective_date),
        ),
        row(
            "expiration_date",
            "submission.expiration_date",
            submission.expiration_date,
            day(submission.expiration_date),
        ),
        row(
            "prior_carrier",
            "submission.prior_carrier",
            submission.prior_carrier,
            submission.prior_carrier,
        ),
    ]
    if cover.property:
        p = cover.property
        coverage += [
            row(
                "property.governing_state",
                "coverage.property.governing_state",
                p.governing_state,
                p.governing_state,
            ),
            row(
                "property.deductible",
                "coverage.property.deductible",
                p.deductible,
                money(p.deductible),
            ),
            row(
                "property.valuation",
                "coverage.property.valuation",
                p.valuation,
                f.VALUATION_NAMES[p.valuation],
            ),
        ]
    if cover.general_liability:
        g = cover.general_liability
        coverage += [
            row(
                f"gl.{name}",
                f"coverage.general_liability.{name}",
                getattr(g, name),
                money(getattr(g, name)),
            )
            for name in ("each_occurrence", "general_aggregate", "products_aggregate", "deductible")
        ]
        coverage.append(
            row(
                "gl.governing_state",
                "coverage.general_liability.governing_state",
                g.governing_state,
                g.governing_state,
            )
        )
    if cover.excess:
        excess = cover.excess
        coverage += [
            row("excess.limit", "coverage.excess.limit", excess.limit, money(excess.limit)),
            row(
                "excess.governing_state",
                "coverage.excess.governing_state",
                excess.governing_state,
                excess.governing_state,
            ),
        ]

    # -- header ----------------------------------------------------------------
    pdf.line(caption["title"], size=15, bold=True)
    pdf.down(2)
    pdf.line(f"Submitted by {broker.name}", size=9)
    pdf.line(f"Producer: {producer.name}  |  {producer.email}  |  {producer.phone}", size=9)
    pdf.down(4)
    pdf.rule()

    def section(title: str, rows: list[Row]) -> None:
        pdf.ensure(60)
        pdf.down(4)
        pdf.line(title, size=11, bold=True)
        pdf.down(2)
        if style == "plain":
            for name, field, value, text in rows:
                pdf.ensure(14)
                pdf.put(MARGIN, f"{name}:", size=9)
                pdf.put(MARGIN + 230, text, size=9, bold=True)
                if field:
                    labels.add(field, value, text, page=pdf.page)
                pdf.down(14)
        else:
            width = (pdf.right - MARGIN) / 2
            for start in range(0, len(rows), 2):
                pdf.ensure(34)
                top = pdf.y + 9
                for column, (name, field, value, text) in enumerate(rows[start : start + 2]):
                    x = MARGIN + column * width
                    pdf.box(x, top, width, 30)
                    pdf.put(x + 4, name, size=6)
                    pdf.y -= 13
                    pdf.put(x + 4, text, size=9.5)
                    pdf.y += 13
                    if field:
                        labels.add(field, value, text, page=pdf.page)
                pdf.down(30)
            pdf.down(4)

    section(caption["applicant"], applicant)
    section(caption["coverage"], coverage)

    # -- premises --------------------------------------------------------------
    def table_header(title: str, columns: list[tuple[float, str]]) -> None:
        pdf.ensure(54)
        pdf.down(6)
        pdf.line(title, size=11, bold=True)
        pdf.down(2)
        for x, heading in columns:
            pdf.put(x, heading, size=8, bold=True)
        pdf.down(4)
        pdf.rule(gap=10)

    premises_columns = [
        (MARGIN, "Loc" if style == "plain" else "PREM #"),
        (MARGIN + 40, "Street address"),
        (MARGIN + 250, "City"),
        (MARGIN + 380, "State"),
        (MARGIN + 430, "ZIP"),
    ]
    table_header(caption["premises"], premises_columns)
    for index, location in enumerate(submission.locations):
        if pdf.ensure(14):
            table_header(caption["premises"] + " (continued)", premises_columns)
        a = location.address
        cells = [
            ("number", location.number, str(location.number)),
            ("street", a.street, a.street),
            ("city", a.city, a.city),
            ("state", a.state, a.state),
            ("postal_code", a.postal_code, a.postal_code),
        ]
        for (x, _), (name, value, text) in zip(premises_columns, cells, strict=True):
            pdf.put(x, text, size=9)
            labels.add(f"locations[{index}].{name}", value, text, page=pdf.page)
        pdf.down(14)

    # -- liability classes -----------------------------------------------------
    if submission.liability_exposures:
        class_columns = [
            (MARGIN, "Class code"),
            (MARGIN + 70, "Description"),
            (MARGIN + 340, "Exposure basis"),
            (pdf.right, "Annual exposure"),
        ]
        table_header(caption["classes"], class_columns[:3])
        pdf.y += 14
        pdf.put(pdf.right, "Annual exposure", size=8, bold=True, right=True)
        pdf.y -= 14
        for index, exposure in enumerate(submission.liability_exposures):
            pdf.ensure(14)
            amount = (
                f"{exposure.exposure_amount:,.0f}"
                if exposure.exposure_basis == "area"
                else money(exposure.exposure_amount)
            )
            cells = [
                ("class_code", exposure.class_code, exposure.class_code),
                ("class_description", exposure.class_description, exposure.class_description),
                ("exposure_basis", exposure.exposure_basis, f.BASIS_NAMES[exposure.exposure_basis]),
            ]
            for (x, _), (name, value, text) in zip(class_columns, cells, strict=False):
                pdf.put(x, text, size=9)
                labels.add(f"exposures[{index}].{name}", value, text, page=pdf.page)
            pdf.put(pdf.right, amount, size=9, right=True)
            labels.add(
                f"exposures[{index}].exposure_amount",
                exposure.exposure_amount,
                amount,
                page=pdf.page,
            )
            pdf.down(14)

    pdf.ensure(70)
    pdf.down(20)
    pdf.line(
        "The applicant confirms that the statements in this application are true and complete.",
        size=8,
    )
    pdf.down(16)
    pdf.line("Signature: ______________________________      Date: ______________", size=9)

    return RenderedDocument(
        kind="application",
        layout=style,
        filename=filename,
        content_type=PDF,
        data=pdf.finish(),
        labels=labels.items,
        submission_reference=submission.reference,
    )
