"""The application, in our own layout. Two styles, so extraction is not tuned to one."""

from __future__ import annotations

from collections.abc import Callable, Sequence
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
from uw_synth.documents.pdf import MARGIN, PdfWriter, wrap
from uw_synth.models import Broker, Insured, Producer, Submission

# A table column: offset from the margin (or the right edge, for a right-aligned column),
# its heading, and whether it is aligned right.
Column = tuple[float, str, bool]
# A cell: field path or None, value, text as printed.
Cell = tuple[str | None, Any, str]
# A table row: its cells, a note on a line below (or None), and optionally the values
# printed inside its cells.
TableRow = tuple[Sequence[Cell], Cell | None] | tuple[Sequence[Cell], Cell | None, Sequence[Cell]]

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
        "excess.attachment_point": "Excess attaches at",
        "property.expiring_premium": "Property: expiring premium",
        "gl.expiring_premium": "Liability: expiring premium",
        "excess.expiring_premium": "Excess: expiring premium",
        "broker": "Broker",
        "office": "Broker's office",
        "retailer": "Retail broker",
        "named": "Named insureds",
        "named.more": "Further named insureds are listed on the attached schedule of named "
        "insureds.",
        "premises": "Premises",
        "classes": "Exposures by line",
        "periods": "Exposure in earlier policy years",
        "underlying": "Schedule of underlying insurance",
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
        "excess.attachment_point": "EXCESS ATTACHMENT POINT",
        "property.expiring_premium": "PROPERTY EXPIRING PREMIUM",
        "gl.expiring_premium": "GL EXPIRING PREMIUM",
        "excess.expiring_premium": "EXCESS EXPIRING PREMIUM",
        "broker": "Section 3. Producer",
        "office": "PRODUCING OFFICE",
        "retailer": "RETAIL AGENT",
        "named": "Section 4. Named insureds",
        "named.more": "SEE ATTACHED SCHEDULE OF NAMED INSUREDS FOR ADDITIONAL NAMED INSUREDS",
        "premises": "Section 5. Schedule of premises",
        "classes": "Section 6. Exposures",
        "periods": "Section 7. Prior years' exposure",
        "underlying": "Section 8. Underlying insurance",
    },
}


def render_application(
    submission: Submission,
    insured: Insured,
    broker: Broker,
    producer: Producer,
    style: ApplicationStyle,
    filename: str,
    retailer: Broker | None = None,
    notice: str | None = None,
) -> RenderedDocument:
    caption = _CAPTIONS[style]
    money: Callable[[Decimal], str] = f.money_dollar if style == "plain" else f.money_cents
    day: Callable[[date], str] = f.date_long if style == "plain" else f.date_us
    labels = Labels()
    pdf = PdfWriter(caption["title"], notice=notice)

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
        if p.expiring_premium is not None:
            coverage.append(
                row(
                    "property.expiring_premium",
                    "coverage.property.expiring_premium",
                    p.expiring_premium,
                    money(p.expiring_premium),
                )
            )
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
        if g.expiring_premium is not None:
            coverage.append(
                row(
                    "gl.expiring_premium",
                    "coverage.general_liability.expiring_premium",
                    g.expiring_premium,
                    money(g.expiring_premium),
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
        if excess.attachment_point is not None:
            coverage.append(
                row(
                    "excess.attachment_point",
                    "coverage.excess.attachment_point",
                    excess.attachment_point,
                    money(excess.attachment_point),
                )
            )
        if excess.expiring_premium is not None:
            coverage.append(
                row(
                    "excess.expiring_premium",
                    "coverage.excess.expiring_premium",
                    excess.expiring_premium,
                    money(excess.expiring_premium),
                )
            )
    office = next((o for o in broker.offices if o.id == submission.office_id), None)
    producing: list[Row] = []
    if office is not None:
        producing.append(row("office", "broker.office", office.name, office.name))
    if retailer is not None:
        producing.append(row("retailer", "broker.retailer", retailer.name, retailer.name))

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
                # A value too long for the line (five lines of business) wraps under itself.
                parts = wrap(text, pdf.right - MARGIN - 230, size=9, bold=True)
                pdf.ensure(14 * len(parts))
                pdf.put(MARGIN, f"{name}:", size=9)
                for number, part in enumerate(parts):
                    if number:
                        pdf.down(12)
                    pdf.put(MARGIN + 230, part, size=9, bold=True)
                if field:
                    labels.add(field, value, text, page=pdf.page)
                pdf.down(14)
        else:
            width = (pdf.right - MARGIN) / 2
            for start in range(0, len(rows), 2):
                pair = rows[start : start + 2]
                # A value too long for its box wraps inside it, and both boxes grow to match.
                cells = [wrap(text, width - 8, size=9.5) for _, _, _, text in pair]
                extra = 11.0 * (max(len(c) for c in cells) - 1)
                pdf.ensure(34 + extra)
                top = pdf.y + 9
                for column, (name, field, value, text) in enumerate(pair):
                    x = MARGIN + column * width
                    pdf.box(x, top, width, 30 + extra)
                    pdf.put(x + 4, name, size=6)
                    for number, part in enumerate(cells[column]):
                        pdf.y -= 13 + 11 * number
                        pdf.put(x + 4, part, size=9.5)
                        pdf.y += 13 + 11 * number
                    if field:
                        labels.add(field, value, text, page=pdf.page)
                pdf.down(30 + extra)
            pdf.down(4)

    section(caption["applicant"], applicant)
    section(caption["coverage"], coverage)
    if producing:
        section(caption["broker"], producing)

    size = 7.5

    def table(title: str, columns: list[Column], rows: Sequence[TableRow]) -> None:
        """A table with a heading row. A row may carry a note on a line of its own below,
        and values printed inside one of its cells (labelled on the row's page)."""

        def header(text: str) -> None:
            pdf.ensure(54)
            pdf.down(6)
            pdf.line(text, size=11, bold=True)
            pdf.down(2)
            for x, heading, right in columns:
                at = pdf.right - x if right else MARGIN + x
                pdf.put(at, heading, size=7.5, bold=True, right=right)
            pdf.down(4)
            pdf.rule(gap=10)

        header(title)
        for cells, note, *inside in rows:
            if pdf.ensure(26 if note else 13):
                header(title + " (continued)")
            for field, value, text in inside[0] if inside else []:
                if field:
                    labels.add(field, value, text, page=pdf.page)
            for (x, _, right), (field, value, text) in zip(columns, cells, strict=True):
                if not text:
                    continue  # left blank: the ground truth has no value
                at = pdf.right - x if right else MARGIN + x
                pdf.put(at, text, size=size, right=right)
                if field:
                    labels.add(field, value, text, page=pdf.page)
            pdf.down(12)
            if note is not None:
                field, value, text = note
                pdf.put(MARGIN + 12, text, size=size)
                if field:
                    labels.add(field, value, text, page=pdf.page)
                pdf.down(12)

    # -- named insureds ----------------------------------------------------------
    if submission.named_insureds:
        first = submission.named_insureds[0]
        key = "named_insureds[0]"
        table(
            caption["named"],
            [(0, "Name", False), (250, "Relation", False), (340, "State", False),
             (380, "Federal tax ID", False)],
            [
                (
                    [
                        (f"{key}.name", first.name, first.name),
                        (f"{key}.relation", first.relation, f.RELATION_NAMES[first.relation]),
                        (f"{key}.state", first.state, first.state or ""),
                        (f"{key}.tax_id", first.tax_id, first.tax_id or ""),
                    ],
                    (f"{key}.operations", first.operations, first.operations)
                    if first.operations
                    else None,
                )
            ],
        )  # fmt: skip
        if submission.named_insured_schedule:
            pdf.line(caption["named.more"], size=8)

    # -- premises --------------------------------------------------------------
    premises_columns: list[Column] = [
        (0, "Loc" if style == "plain" else "PREM #", False),
        (40, "Street address", False),
        (250, "City", False),
        (380, "State", False),
        (430, "ZIP", False),
    ]
    premises: list[TableRow] = []
    for index, location in enumerate(submission.locations):
        a, key = location.address, f"locations[{index}]"
        premises.append(
            (
                [
                    (f"{key}.number", location.number, str(location.number)),
                    (f"{key}.street", a.street, a.street),
                    (f"{key}.city", a.city, a.city),
                    (f"{key}.state", a.state, a.state),
                    (f"{key}.postal_code", a.postal_code, a.postal_code),
                ],
                None,
            )
        )
    table(caption["premises"], premises_columns, premises)

    # -- exposures by line -------------------------------------------------------
    if submission.exposures:
        rows: list[TableRow] = []
        for index, e in enumerate(submission.exposures):
            key = f"exposures[{index}]"
            measured = f.MEASURE_NAMES[e.measure]
            if e.unit_label:
                measured = f"{measured} ({e.unit_label})"
            amount = f.amount_text(e.measure, e.amount, money) if e.amount is not None else ""
            rows.append(
                (
                    [
                        (f"{key}.line", e.line, f.LINE_NAMES[e.line]),
                        (f"{key}.class_code", e.class_code, e.class_code or ""),
                        (
                            f"{key}.class_description",
                            e.class_description,
                            e.class_description or "",
                        ),
                        (f"{key}.state", e.state, e.state or ""),
                        (f"{key}.measure", e.measure, measured),
                        (f"{key}.amount", e.amount, amount),
                    ],
                    None,
                    [(f"{key}.unit_label", e.unit_label, e.unit_label)] if e.unit_label else [],
                )
            )
        table(
            caption["classes"],
            [(0, "Line", False), (86, "Class", False), (124, "Description", False),
             (350, "State", False), (376, "Measured by", False), (0, "Amount", True)],
            rows,
        )  # fmt: skip

    # -- earlier years -------------------------------------------------------------
    if submission.exposure_periods:
        table(
            caption["periods"],
            [(0, "Line", False), (100, "Measured by", False), (190, "Policy period from", False),
             (290, "To", False), (380, "Estimated or audited", False), (0, "Amount", True)],
            [
                (
                    [
                        (f"{key}.line", p.line, f.LINE_NAMES[p.line]),
                        (f"{key}.measure", p.measure, f.MEASURE_NAMES[p.measure]),
                        (f"{key}.period_start", p.period_start, day(p.period_start)),
                        (f"{key}.period_end", p.period_end, day(p.period_end)),
                        (f"{key}.kind", p.kind, f.PERIOD_KIND_NAMES[p.kind]),
                        (f"{key}.amount", p.amount, f.amount_text(p.measure, p.amount, money)),
                    ],
                    None,
                )
                for index, p in enumerate(submission.exposure_periods)
                for key in [f"exposure_periods[{index}]"]
            ],
        )  # fmt: skip

    # -- underlying insurance ------------------------------------------------------
    if submission.underlying:
        table(
            caption["underlying"],
            [(0, "Line", False), (78, "Carrier", False), (172, "From", False),
             (242, "To", False), (140, "Each occurrence", True), (70, "Aggregate", True),
             (0, "Premium", True)],
            [
                (
                    [
                        (f"{key}.line", u.line, f.UNDERLYING_NAMES[u.line]),
                        (f"{key}.carrier", u.carrier, u.carrier),
                        (f"{key}.period_start", u.period_start, day(u.period_start)),
                        (f"{key}.period_end", u.period_end, day(u.period_end)),
                        (f"{key}.limit_each", u.limit_each, money(u.limit_each)),
                        (
                            f"{key}.limit_aggregate",
                            u.limit_aggregate,
                            money(u.limit_aggregate) if u.limit_aggregate is not None else "",
                        ),
                        (
                            f"{key}.premium",
                            u.premium,
                            money(u.premium) if u.premium is not None else "",
                        ),
                    ],
                    (f"{key}.description", u.description, u.description)
                    if u.description
                    else None,
                )
                for index, u in enumerate(submission.underlying)
                for key in [f"underlying[{index}]"]
            ],
        )  # fmt: skip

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
