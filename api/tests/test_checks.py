"""Every provider's output is checked, not trusted. Each test breaks one thing."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from app.enums import DocumentType, Evidence
from app.extraction import fields, sheets
from app.extraction.builtin import loss_runs, spreadsheet
from app.extraction.interface import (
    ExtractedValue,
    ExtractionResult,
    PageText,
    StoredDocument,
)
from app.intake import checks, text
from app.intake.checks import DocumentValues
from app.models import Fact, Submission
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_after_a_deletion import ALDER, Office, office  # noqa: F401
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox
from uw_synth.documents import RenderedDocument, Variant, render_documents

Upload = Callable[..., dict[str, Any]]
PDF = "application/pdf"


def _stored(document: RenderedDocument) -> StoredDocument:
    pages = text.extract_pages(document.filename, document.content_type, document.data)
    return StoredDocument(
        id=uuid.uuid4(),
        filename=document.filename,
        content_type=document.content_type,
        sha256="",
        data=document.data,
        pages=[PageText(number=n, text=t) for n, t in enumerate(pages, start=1)],
    )


def _result(document: RenderedDocument, **changes: dict[str, Any] | None) -> ExtractionResult:
    """A perfect reading of `document`, with some values changed or (None) left out."""
    values = []
    workbook = None if document.content_type == PDF else sheets.open_workbook(document.data)
    for label in document.labels:
        change = changes.get(label.field, {})
        if change is None:
            continue
        quote = label.text
        if workbook is not None and label.cell:
            # A provider quotes a cell as the workbench reads it.
            quote = sheets.cell_text(sheets.read_cell(workbook, label.cell))
        values.append(
            ExtractedValue(
                **{
                    "field": label.field,
                    "value": label.value,
                    "page": label.page,
                    "cell": label.cell,
                    "quote": quote,
                    "confidence": 0.9,
                    **change,
                }
            )
        )
    return ExtractionResult(provider="test", version="0", values=values)


def _kind(inbox: Inbox, variant: Variant, kind: str) -> RenderedDocument:
    """The package's document of one kind (the package may also carry schedules)."""
    return next(d for d in _documents(inbox, variant) if d.kind == kind)


def _documents(inbox: Inbox, variant: Variant) -> list[RenderedDocument]:
    # A property submission, so its package has all three documents.
    with_property = [s for s in inbox.dataset.submissions if "property" in s.lines]
    submission = max(with_property, key=lambda s: len(s.losses))
    return render_documents(inbox.dataset, submission, variant)


PDFS = Variant(application="plain", statement_of_values="pdf", loss_run="pdf_table")
SHEETS = Variant(application="boxed", statement_of_values="xlsx_titled", loss_run="xlsx_block")
DETAIL = Variant(application="plain", statement_of_values="pdf", loss_run="pdf_detail")


def test_a_correct_reading_passes_every_check(inbox: Inbox) -> None:
    for variant in (PDFS, SHEETS, DETAIL):
        for document in _documents(inbox, variant):
            kind = DocumentType(document.kind)
            values, findings = checks.check_result(_stored(document), kind, _result(document))
            assert len(values) == len(document.labels)
            assert all(v.evidence == Evidence.VERIFIED for v in values), document.layout
            assert all(not v.flags for v in values)
            problems = [f for f in findings if f.severity != "info"]
            if document.layout == "xlsx_block":
                # The spreadsheet layout lists claims but states no policy periods by line.
                assert [f.code for f in problems] == ["loss_run_not_by_line"]
            else:
                assert problems == [], document.layout


def test_a_loss_run_must_be_by_line_of_business(inbox: Inbox) -> None:
    table = next(d for d in _documents(inbox, PDFS) if d.kind == "loss_run")
    periods = [label for label in table.labels if label.field.startswith("loss_periods[")]
    assert periods, "the table layout states its policy periods by line"

    def codes(**changes: dict[str, Any] | None) -> dict[str, checks.Finding]:
        _, findings = checks.check_result(
            _stored(table), DocumentType.LOSS_RUN, _result(table, **changes)
        )
        return {f.code: f for f in findings}

    assert "loss_run_not_by_line" not in codes()

    # No policy period by line at all: an error, in the owner's words.
    found = codes(**{label.field: None for label in periods})["loss_run_not_by_line"]
    assert found.severity == "error"
    assert found.message == (
        "Loss run needs to be by line of business: it gives no policy periods by line"
    )

    # Periods for one line only, while the loss run lists claims on another.
    lines = {
        label.field.split(".")[0]: label.value for label in periods if label.field.endswith(".line")
    }
    kept = sorted(set(lines.values()))[0]
    dropped = {label.field: None for label in periods if lines[label.field.split(".")[0]] != kept}
    claimed = {
        label.value for label in table.labels
        if label.field.startswith("claims[") and label.field.endswith(".line")
    }  # fmt: skip
    assert ("loss_run_not_by_line" in codes(**dropped)) == bool(claimed - {kept})


def test_the_submission_needs_attention_for_a_loss_run_not_by_line() -> None:
    loss_run = checks.DocumentValues(
        uuid.uuid4(), "claims-detail.pdf", DocumentType.LOSS_RUN,
        {"claims[0].claim_number": "C-1", "claims[0].line": "property"},
    )  # fmt: skip
    (found,) = [f for f in checks.cross_document([loss_run]) if f.code == "loss_run_not_by_line"]
    assert found.severity == "error"
    assert found.message == (
        "claims-detail.pdf: Loss run needs to be by line of business: it gives no policy "
        "periods by line"
    )


def test_a_quote_that_is_not_on_the_page_is_caught(inbox: Inbox) -> None:
    application = _kind(inbox, PDFS, "application")
    changes: dict[str, dict[str, Any] | None] = {
        "insured.tax_id": {"value": "00-1234567", "quote": "00-1234567"},
        "insured.city": {"page": 9},
    }
    result = _result(application, **changes)
    values, findings = checks.check_result(_stored(application), DocumentType.APPLICATION, result)
    by_path = {v.path.text: v for v in values}
    for path in ("insured.tax_id", "insured.city"):
        assert by_path[path].evidence == Evidence.NOT_FOUND
        assert by_path[path].confidence <= Decimal("0.3")
        assert by_path[path].flags
    finding = next(f for f in findings if f.code == "evidence_not_found")
    assert sorted(finding.fields) == ["insured.city", "insured.tax_id"]
    assert by_path["insured.legal_name"].evidence == Evidence.VERIFIED


def test_a_cell_that_does_not_hold_the_quoted_text_is_caught(inbox: Inbox) -> None:
    loss_run = _kind(inbox, SHEETS, "loss_run")
    result = _result(loss_run, **{"claims[0].paid": {"value": "1", "quote": "1"}})
    values, _ = checks.check_result(_stored(loss_run), DocumentType.LOSS_RUN, result)
    by_path = {v.path.text: v for v in values}
    assert by_path["claims[0].paid"].evidence == Evidence.NOT_FOUND
    assert by_path["claims[1].paid"].evidence == Evidence.VERIFIED


def test_a_real_quote_that_does_not_show_the_number_is_caught(inbox: Inbox) -> None:
    application = _kind(inbox, PDFS, "application")
    # The quote is on the page, but it is not where this number came from.
    result = _result(application, **{"insured.annual_revenue": {"value": "123456789"}})
    values, findings = checks.check_result(_stored(application), DocumentType.APPLICATION, result)
    revenue = next(v for v in values if v.path.text == "insured.annual_revenue")
    assert revenue.evidence == Evidence.VERIFIED
    assert revenue.flags and revenue.confidence <= Decimal("0.3")
    assert "quote_value_mismatch" in {f.code for f in findings}


def test_values_without_evidence_still_work_but_are_marked(inbox: Inbox) -> None:
    application = _kind(inbox, PDFS, "application")
    result = _result(
        application, **{"insured.legal_name": {"page": None, "quote": None, "confidence": None}}
    )
    values, findings = checks.check_result(_stored(application), DocumentType.APPLICATION, result)
    name = next(v for v in values if v.path.text == "insured.legal_name")
    assert name.evidence == Evidence.UNEVIDENCED
    assert name.confidence == Decimal("0.5")
    assert name.flags == ["The provider gave no page, cell or quote for this value"]
    assert "unevidenced" in {f.code for f in findings}


def test_values_that_are_not_what_the_schema_asks_for_are_rejected(inbox: Inbox) -> None:
    application = _kind(inbox, PDFS, "application")
    result = _result(
        application,
        **{
            "submission.effective_date": {"value": "next spring"},
            "insured.employees": {"value": "about forty"},
        },
    )
    result.values.append(ExtractedValue(field="insured.shoe_size", value="9"))
    result.values.append(ExtractedValue(field="claims[0].paid", value="100"))  # wrong document
    values, findings = checks.check_result(_stored(application), DocumentType.APPLICATION, result)
    paths = {v.path.text for v in values}
    assert "submission.effective_date" not in paths and "insured.employees" not in paths
    codes = [f.code for f in findings]
    assert codes.count("invalid_value") == 2
    assert codes.count("unknown_field") == 2


def test_a_missing_claim_amount_means_the_totals_cannot_be_reconciled(inbox: Inbox) -> None:
    """Missing is not zero: a claim with no paid amount makes the paid total unknown."""
    for variant in (PDFS, SHEETS):
        loss_run = _kind(inbox, variant, "loss_run")
        result = _result(loss_run, **{"claims[1].paid": None})  # one amount was missed
        _, findings = checks.check_result(_stored(loss_run), DocumentType.LOSS_RUN, result)
        assert not [f for f in findings if f.code == "totals_disagree"]
        unknown = [f for f in findings if f.code == "cannot_reconcile"]
        assert {f.fields[0] for f in unknown} == {"loss_run.total_paid", "loss_run.total_incurred"}


def test_claims_must_add_up_to_the_stated_totals(inbox: Inbox) -> None:
    for variant in (PDFS, SHEETS):
        loss_run = _kind(inbox, variant, "loss_run")
        claim = next(v for v in _result(loss_run).values if v.field == "claims[1].paid")
        result = _result(
            loss_run, **{"claims[1].paid": {"value": str(Decimal(str(claim.value)) + 999)}}
        )
        _, findings = checks.check_result(_stored(loss_run), DocumentType.LOSS_RUN, result)
        disagreements = [f for f in findings if f.code == "totals_disagree"]
        assert {f.fields[0] for f in disagreements} == {
            "loss_run.total_paid",
            "loss_run.total_incurred",
        }
        assert "but the loss run states" in disagreements[0].message


def test_a_missed_claim_is_caught_by_the_stated_count(inbox: Inbox) -> None:
    loss_run = _kind(inbox, PDFS, "loss_run")
    dropped = {
        label.field: None for label in loss_run.labels if label.field.startswith("claims[0].")
    }
    _, findings = checks.check_result(
        _stored(loss_run), DocumentType.LOSS_RUN, _result(loss_run, **dropped)
    )
    codes = {f.code for f in findings}
    assert {"claim_count_disagrees", "totals_disagree"} <= codes


def test_every_claim_needs_a_status_and_a_date(inbox: Inbox) -> None:
    loss_run = _kind(inbox, PDFS, "loss_run")
    result = _result(loss_run, **{"claims[0].status": None, "claims[2].date_of_loss": None})
    values, findings = checks.check_result(_stored(loss_run), DocumentType.LOSS_RUN, result)
    incomplete = [f for f in findings if f.code == "claim_incomplete"]
    assert len(incomplete) == 2
    assert "has no status" in incomplete[0].message
    assert "has no date of loss" in incomplete[1].message
    # The claim's other values carry the flag to the review screen.
    flagged = next(v for v in values if v.path.text == "claims[0].paid")
    assert flagged.flags == [incomplete[0].message]


def test_a_statement_of_values_must_add_up_to_its_stated_total(inbox: Inbox) -> None:
    sov = _kind(inbox, SHEETS, "statement_of_values")
    contents = next(v for v in _result(sov).values if v.field == "buildings[0].contents_value")
    wrong = str(Decimal(str(contents.value)) + 999)
    result = _result(sov, **{"buildings[0].contents_value": {"value": wrong}})
    _, findings = checks.check_result(_stored(sov), DocumentType.STATEMENT_OF_VALUES, result)
    assert [f.code for f in findings if f.severity == "error"] == ["totals_disagree"]


def test_a_provider_that_returns_nothing_is_a_finding_not_a_crash(inbox: Inbox) -> None:
    application = _kind(inbox, PDFS, "application")
    empty = ExtractionResult(provider="test", version="0", values=[])
    values, findings = checks.check_result(_stored(application), DocumentType.APPLICATION, empty)
    assert values == []
    assert [f.code for f in findings] == ["no_values"]


def _views(inbox: Inbox, **changes: dict[str, Any] | None) -> list[DocumentValues]:
    views = []
    for document in _documents(inbox, PDFS):
        kind = DocumentType(document.kind)
        values, _ = checks.check_result(_stored(document), kind, _result(document, **changes))
        views.append(
            DocumentValues(
                uuid.uuid4(), document.filename, kind, {v.path.text: v.value for v in values}
            )
        )
    return views


def test_documents_that_agree_raise_nothing(inbox: Inbox) -> None:
    assert checks.cross_document(_views(inbox)) == []


def test_documents_that_disagree_are_caught(inbox: Inbox) -> None:
    views = _views(
        inbox,
        **{
            "sov.insured_name": {"value": "Somebody Else Ltd."},
            "loss_run.carrier": {"value": "Another Carrier"},
            "buildings[0].street": {"value": "1 Different St"},
        },
    )
    for view in views:
        for i in view.items("loss_periods"):
            view.values.pop(f"loss_periods[{i}].carrier", None)
    email = {"insured_name": views[0].values["insured.legal_name"], "effective_date": "2020-01-01"}
    findings = checks.cross_document(views, email)
    assert {f.code for f in findings} == {
        "insured_name_differs",
        "carrier_differs",
        "address_differs",
        "effective_date_differs",
    }
    name = next(f for f in findings if f.code == "insured_name_differs")
    assert "Somebody Else Ltd." in name.message and name.fields == ["insured.legal_name"]


GL, WC = "general_liability", "workers_compensation"
OSPREY, GREY, ELM = "Osprey Mutual", "Greyfriars Indemnity", "Elm Peak Mutual"
# The issuer on the paper and each period's line, starting year and own carrier.
Run = tuple[str | None, list[tuple[str, int, str | None]]]
FORMER: Run = (GREY, [(GL, 2022, None), (GL, 2023, None)])


def _carriers(
    desk: Office,
    papers: list[Run],
    effective: bool = True,
    *,
    email_lines: tuple[str, ...] = (GL, WC),
    application_lines: bool = True,
) -> list[dict[str, Any]]:
    values = {
        "submission__prior_carrier": OSPREY,
        "submission__lines": "General liability, Workers compensation",
    }
    if not application_lines:
        del values["submission__lines"]
    if effective:
        values["submission__effective_date"] = "2027-02-01"
    files = [desk.application(**values)]
    for issuer, periods in papers:
        said = {"loss_run.insured_name": ALDER}
        if issuer:
            said["loss_run.carrier"] = issuer
        for n, (line, year, carrier) in enumerate(periods):
            prefix = f"loss_periods[{n}]."
            said[prefix + "line"] = line
            said[prefix + "period_start"] = f"{year}-02-01"
            said[prefix + "period_end"] = f"{year + 1}-02-01"
            if carrier:
                said[prefix + "carrier"] = carrier
        cells = [
            {"field": path, "sheet": "Sheet", "cell": f"B{i}"} for i, path in enumerate(said, 1)
        ]
        files.append(desk._file("loss_run", list(said.items()), {"cells": cells}))
    submission = desk.opens(
        *files,
        lines=email_lines,
        effective="2027-02-01" if effective else "",
    )
    notes = desk.page(submission)["attention"]
    return [note for note in notes if note["code"] == "carrier_differs"]


@pytest.fixture
def read_periods(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read periods from the cells of the workbook as well as claims."""
    monkeypatch.setattr(loss_runs, "extract_spreadsheet", spreadsheet.extract_cells)


@pytest.mark.parametrize(
    "papers",
    [
        pytest.param([(OSPREY, [(GL, 2026, None)]), (GREY, [(WC, 2026, None)])], id="another line"),
        pytest.param([("OSPREY MUTUAL.", [(GL, 2026, None)]), FORMER], id="changed carrier"),
        pytest.param([FORMER], id="only former years"),
        pytest.param([(GREY, [("commercial_auto", 2026, None)])], id="unrequested line"),
        pytest.param([("Elm Peak Claims", [(GL, 2026, OSPREY)])], id="administrator"),
        pytest.param([(None, [])], id="no carrier"),
    ],
)
def test_a_second_or_a_former_carrier_is_no_conflict(
    office: Office,  # noqa: F811
    read_periods: None,
    papers: list[Run],
) -> None:
    assert _carriers(office, papers) == []


@pytest.mark.parametrize(
    ("effective", "papers", "named"),
    [
        pytest.param(True, [FORMER, (GREY, [(GL, 2026, None)])], [(3, GREY)], id="current carrier"),
        pytest.param(
            True,
            [(GREY, [(GL, 2026, None)]), (ELM, [(WC, 2026, None)])],
            [(2, GREY), (3, ELM)],
            id="neither line matches",
        ),
        pytest.param(
            True,
            [(OSPREY, [(GL, 2026, GREY), (WC, 2026, GREY)])],
            [(2, GREY)],
            id="same carrier on two lines",
        ),
        pytest.param(True, [(GREY, [])], [(2, GREY)], id="undated"),
        pytest.param(
            False,
            [(GREY, [(GL, 2025, None), (GL, 2026, None)])],
            [(2, GREY)],
            id="no effective date",
        ),
        pytest.param(
            False,
            [(OSPREY, [(GL, 2025, None)]), (GREY, [(GL, 2026, None)])],
            [(3, GREY)],
            id="latest year only",
        ),
        pytest.param(
            True,
            [(OSPREY, [(GL, 2026, GREY), (WC, 2026, ELM)])],
            [(2, GREY), (2, ELM)],
            id="two periods on one paper",
        ),
    ],
)
def test_the_current_carrier_is_in_doubt_when_no_current_loss_run_is_that_carriers(
    office: Office,  # noqa: F811
    read_periods: None,
    effective: bool,
    papers: list[Run],
    named: list[tuple[int, str]],
) -> None:
    (note,) = _carriers(office, papers, effective)
    assert note["fields"] == ["submission.prior_carrier"]
    said = "; ".join(f"loss_run-{index}.xlsx says {name}" for index, name in named)
    assert (
        note["message"] == "Across documents: The current carrier differs: "
        f"application-1.xlsx says Osprey Mutual; {said}"
    )


@pytest.mark.parametrize(
    ("requested", "line", "conflict"),
    [
        ((GL,), WC, False),
        ((), WC, True),
        ((GL,), "", True),
    ],
)
def test_only_an_explicitly_unrequested_line_can_rule_out_a_carrier(
    office: Office,  # noqa: F811
    read_periods: None,
    requested: tuple[str, ...],
    line: str,
    conflict: bool,
) -> None:
    notes = _carriers(
        office, [(GREY, [(line, 2026, None)])], email_lines=requested, application_lines=False
    )
    assert bool(notes) is conflict


def test_the_applications_lines_take_precedence_over_the_emails_for_carriers(
    office: Office,  # noqa: F811
    read_periods: None,
) -> None:
    auto = "commercial_auto"
    papers: list[Run] = [(GREY, [(auto, 2026, None)]), (ELM, [(WC, 2026, None)])]
    (note,) = _carriers(office, papers, email_lines=(auto,))
    assert ELM in note["message"] and GREY not in note["message"]


# -- through the pipeline: a failed check reaches the reviewer ------------------------


def _facts(db: Session, email: dict[str, Any]) -> dict[str, Fact]:
    submission_id = uuid.UUID(email["submissions"][0]["id"])
    facts = db.scalars(select(Fact).where(Fact.submission_id == submission_id)).all()
    return {f.source_path: f for f in facts if f.source_path}


def test_a_hallucinated_quote_reaches_the_reviewer_as_a_flag(
    upload: Upload, inbox: Inbox, use_model: Callable[..., AnswerKeyModel], db: Session
) -> None:
    def invent(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "extract.application":
            for value in data["values"]:
                if value["field"] == "insured.tax_id":
                    value.update(value="00-0000001", quote="00-0000001")
        return data

    use_model(invent)
    email = upload(inbox.standard)
    fact = _facts(db, email)["insured.tax_id"]
    assert fact.evidence == Evidence.NOT_FOUND
    assert fact.flags == [f"The quoted text was not found at page {fact.page}"]
    assert fact.confidence <= Decimal("0.3")
    application = next(d for d in email["documents"] if d["type"] == "application")
    assert "evidence_not_found" in {f["code"] for f in application["latest_run"]["findings"]}


def test_the_second_reading_catches_a_wrong_critical_value(
    upload: Upload, inbox: Inbox, use_model: Callable[..., AnswerKeyModel], db: Session
) -> None:
    truth, _ = inbox.truth(inbox.standard.submission_references[0])

    def misread(task: str, data: dict[str, Any]) -> dict[str, Any]:
        # The extractor picks up the expiration date as the effective date. The quote is
        # real text on the page, so the evidence check alone would not catch it.
        if task == "extract.application":
            values = {v["field"]: v for v in data["values"]}
            wrong = values["submission.expiration_date"]
            values["submission.effective_date"].update(value=wrong["value"], quote=wrong["quote"])
        return data

    model = use_model(misread)
    email = upload(inbox.standard)
    assert model.calls.count("judge.critical") == 3  # once per document
    fact = _facts(db, email)["submission.effective_date"]
    assert fact.evidence == Evidence.VERIFIED
    assert fact.value == truth.expiration_date.isoformat()
    assert any(
        flag.startswith("A second reading disagrees") and truth.effective_date.isoformat() in flag
        for flag in fact.flags
    )
    assert fact.confidence <= Decimal("0.4")
    # The broker's email gave the right date, so the cross-document check objects too.
    submission = db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))
    assert [a["code"] for a in submission.attention] == ["effective_date_differs"]
    assert any(flag.startswith("Across documents") for flag in fact.flags)


def test_a_loss_run_that_does_not_add_up_is_reported_on_its_run(
    upload: Upload, inbox: Inbox, use_model: Callable[..., AnswerKeyModel], db: Session
) -> None:
    rendered = next(
        e
        for e in inbox.emails
        if len(e.documents) == 3
        and len(e.submission_references) == 1
        and e.documents[2].content_type == "application/pdf"
        and len(inbox.truth(e.submission_references[0])[0].losses) >= 2
    )

    def miss_one(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "extract.loss_run":
            data["values"] = [v for v in data["values"] if not v["field"].startswith("claims[1].")]
        return data

    use_model(miss_one)
    email = upload(rendered)
    loss_run = next(d for d in email["documents"] if d["type"] == "loss_run")
    codes = {f["code"] for f in loss_run["latest_run"]["findings"]}
    assert "totals_disagree" in codes


def test_a_building_without_a_value_means_the_statement_cannot_be_reconciled(
    inbox: Inbox,
) -> None:
    """Missing is not zero: a building with no contents value makes the total unknown."""
    sov = _kind(inbox, SHEETS, "statement_of_values")
    result = _result(sov, **{"buildings[0].contents_value": None})
    _, findings = checks.check_result(_stored(sov), DocumentType.STATEMENT_OF_VALUES, result)
    codes = [f.code for f in findings]
    assert "cannot_reconcile" in codes and "totals_disagree" not in codes


def test_a_quoted_number_must_equal_the_value_not_just_share_its_digits() -> None:
    shows = checks._quote_shows
    assert shows("money", Decimal("2000000.00"), "Limit $2,000,000") is True
    assert shows("money", Decimal("2.00"), "Limit $2,000,000") is False
    assert shows("integer", 25, "Paid $1,250,000") is False
    assert shows("money", Decimal("5000.00"), "Recovery (5,000.00)") is True
    assert shows("money", Decimal("2500000.00"), "TIV 2.5M") is True
    assert shows("money", Decimal("2.50"), "TIV 2.5M") is False
    assert shows("number", Decimal("0.15"), "Rate 15%") is True


def test_a_quoted_date_must_be_the_value() -> None:
    shows = checks._quote_shows
    assert shows("date", date(2026, 3, 1), "Effective 3/1/2026") is True
    assert shows("date", date(2026, 3, 1), "Effective March 1, 2026") is True
    assert shows("date", date(2026, 3, 1), "Effective 1 Mar 2026") is True
    assert shows("date", date(2026, 3, 1), "2026-03-01") is True
    assert shows("date", date(2026, 11, 5), "Loss date 11-05-2026") is True
    assert shows("date", date(2026, 11, 5), "Loss date 11-05-26") is True
    assert shows("date", date(2023, 3, 1), "Effective 3/1/2026") is False
    assert shows("date", date(2026, 3, 1), "Effective in the spring") is False
    # Text, yes or no and choices are read by a person, not compared by code.
    assert shows("boolean", True, "Yes") is None
    assert shows("text", "Acme", "Insured: Acme") is None


def test_a_real_quote_that_shows_another_date_is_caught(inbox: Inbox) -> None:
    application = _kind(inbox, PDFS, "application")
    dated = next(label for label in application.labels if fields_spec(label.field).type == "date")
    result = _result(application, **{dated.field: {"value": "1999-01-01"}})
    values, findings = checks.check_result(_stored(application), DocumentType.APPLICATION, result)
    value = next(v for v in values if v.path.text == dated.field)
    assert value.evidence == Evidence.VERIFIED  # the quote is on the page
    assert value.flags and value.confidence <= Decimal("0.3")
    assert "quote_value_mismatch" in {f.code for f in findings}


def fields_spec(field: str) -> Any:
    path = fields.parse_path(field, DocumentType.APPLICATION)
    assert path is not None
    return path.spec


@pytest.mark.parametrize(
    ("application_date", "email_date", "last_start", "conflict"),
    [
        ("", "2027-02-01", 2023, False),
        ("", "2027-02-01", 2026, True),
        ("2024-02-01", "2027-02-01", 2023, True),
        ("", "no date", 2023, True),
    ],
)
def test_the_email_dates_the_carrier_comparison_only_without_an_application_date(
    office: Office,  # noqa: F811
    read_periods: None,
    application_date: str,
    email_date: str,
    last_start: int,
    conflict: bool,
) -> None:
    stated = {"submission__prior_carrier": OSPREY}
    if application_date:
        stated["submission__effective_date"] = application_date
    values = {"loss_run.carrier": GREY}
    for i, year in enumerate((2022, last_start)):
        prefix = f"loss_periods[{i}]."
        values[prefix + "line"] = GL
        values[prefix + "period_start"] = f"{year}-02-01"
        values[prefix + "period_end"] = f"{year + 1}-02-01"
    cells = [{"field": p, "sheet": "Sheet", "cell": f"B{n}"} for n, p in enumerate(values, 1)]
    run = office._file("loss_run", list(values.items()), {"cells": cells})
    s = office.opens(office.application(**stated), run, lines=(GL,), effective=email_date)
    codes = [note["code"] for note in office.page(s)["conflicts"]]
    assert codes.count("carrier_differs") == int(conflict)
    assert codes.count("effective_date_differs") == int(bool(application_date))
