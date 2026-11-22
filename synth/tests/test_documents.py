"""The rendered documents say what the ground truth says, where the labels say it."""

from __future__ import annotations

import email
import io
import re
from datetime import date
from email import policy

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from uw_synth import generate
from uw_synth.cli import sample_inbox
from uw_synth.documents import (
    APPLICATION_STYLES,
    LOSS_RUN_LAYOUTS,
    SCHEDULE_FORMATS,
    SOV_FORMATS,
    RenderedDocument,
    Variant,
    cycled_variant,
    render_documents,
    render_email,
    render_late_loss_run,
)

AS_OF = date(2026, 11, 16)
DATASET = generate(as_of=AS_OF, count=24)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _check_labels(document: RenderedDocument) -> None:
    assert document.labels
    if document.content_type == "application/pdf":
        pages = [_squash(p.extract_text()) for p in PdfReader(io.BytesIO(document.data)).pages]
        for label in document.labels:
            assert label.page is not None and label.cell is None
            assert _squash(label.text) in pages[label.page - 1], (document.layout, label)
    else:
        workbook = load_workbook(io.BytesIO(document.data))
        for label in document.labels:
            assert label.cell is not None and label.page is None
            sheet, ref = label.cell.split("!")
            assert workbook[sheet][ref].value is not None, (document.layout, label)


@pytest.mark.parametrize("index", range(12))
def test_every_label_is_printed_where_it_says(index: int) -> None:
    # Twelve submissions in rotation cover every layout of every document.
    submission = DATASET.submissions[index]
    for document in render_documents(DATASET, submission, cycled_variant(index)):
        _check_labels(document)


def test_rotation_covers_every_layout() -> None:
    variants = [cycled_variant(i) for i in range(12)]
    assert {v.application for v in variants} == set(APPLICATION_STYLES)
    assert {v.statement_of_values for v in variants} == set(SOV_FORMATS)
    assert {v.loss_run for v in variants} == set(LOSS_RUN_LAYOUTS)


def test_rendering_is_deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    again = generate(as_of=AS_OF, count=24)
    # Not even the clock may leak into a file: render the second set "a year later".
    import datetime as real

    class Later(real.datetime):
        @classmethod
        def now(cls, tz: real.tzinfo | None = None) -> Later:
            return cls(2031, 5, 4, 3, 2, 1, tzinfo=tz)

        @classmethod
        def utcnow(cls) -> Later:
            return cls(2031, 5, 4, 3, 2, 1)

    monkeypatch.setattr(real, "datetime", Later)
    for index in range(6):
        first = render_email(DATASET, DATASET.submissions[index], cycled_variant(index))
        second = render_email(again, again.submissions[index], cycled_variant(index))
        assert first.data == second.data


def test_labels_carry_the_ground_truth() -> None:
    submission = next(
        s for s in DATASET.submissions if s.losses and s.exposures and "property" in s.lines
    )
    variant = Variant(application="plain", statement_of_values="pdf", loss_run="pdf_table")
    application, sov, *_, loss_run = render_documents(DATASET, submission, variant)
    by_field = {label.field: label.value for label in application.labels}
    insured = next(i for i in DATASET.insureds if i.id == submission.insured_id)
    assert by_field["insured.legal_name"] == insured.legal_name
    assert by_field["submission.effective_date"] == submission.effective_date.isoformat()
    assert by_field["submission.lines"] == list(submission.lines)
    assert by_field["exposures[0].amount"] == str(submission.exposures[0].amount)
    assert by_field["exposures[0].line"] == "general_liability"

    buildings = sum(len(loc.buildings) for loc in submission.locations)
    assert len([x for x in sov.labels if x.field.endswith(".building_value")]) == buildings

    claims = {label.field: label.value for label in loss_run.labels}
    assert claims["loss_run.claim_count"] == len(submission.losses)
    assert claims["loss_run.total_paid"] == str(sum(c.paid for c in submission.losses))
    statuses = [v for k, v in claims.items() if k.endswith(".status")]
    assert len(statuses) == len(submission.losses)
    assert set(statuses) <= {"open", "closed", "reopened"}
    # The loss run says which line each policy period covers, claims or not.
    covered = [label for label in loss_run.labels if label.field.startswith("loss_periods[")]
    assert len([x for x in covered if x.field.endswith(".line")]) == len(submission.loss_periods)


def test_a_statement_of_values_comes_only_with_property() -> None:
    for submission in DATASET.submissions:
        kinds = [d.kind for d in render_documents(DATASET, submission)]
        assert ("statement_of_values" in kinds) == ("property" in submission.lines)


def test_the_application_states_the_triage_fields() -> None:
    submission = next(
        s
        for s in DATASET.submissions
        if s.requested_coverage.excess and s.requested_coverage.general_liability
    )
    insured = next(i for i in DATASET.insureds if i.id == submission.insured_id)
    application = render_documents(DATASET, submission)[0]
    by_field = {label.field: label.value for label in application.labels}
    excess, liability = (
        submission.requested_coverage.excess,
        submission.requested_coverage.general_liability,
    )
    assert excess is not None and liability is not None
    assert by_field["coverage.excess.limit"] == str(excess.limit)
    assert by_field["coverage.general_liability.governing_state"] == liability.governing_state
    if insured.sic_code:
        assert by_field["insured.sic_code"] == insured.sic_code


def test_the_email_carries_its_attachments_unchanged() -> None:
    rendered = render_email(DATASET, DATASET.submissions[0])
    message = email.message_from_bytes(rendered.data, policy=policy.default)
    assert message["Message-ID"] == rendered.message_id
    attachments = {part.get_filename(): part.get_content() for part in message.iter_attachments()}
    assert attachments == {d.filename: d.data for d in rendered.documents}


def test_a_follow_up_replies_to_the_first_email() -> None:
    with_property = next(s for s in DATASET.submissions if "property" in s.lines)
    first, follow_up = render_late_loss_run(DATASET, with_property)
    assert [d.kind for d in first.documents][:2] == ["application", "statement_of_values"]
    assert "loss_run" not in [d.kind for d in first.documents]
    assert [d.kind for d in follow_up.documents] == ["loss_run"]
    message = email.message_from_bytes(follow_up.data, policy=policy.default)
    assert message["In-Reply-To"] == first.message_id
    assert follow_up.expected == "follow_up"


def test_the_sample_inbox_has_every_kind_of_email() -> None:
    dataset = generate(as_of=AS_OF, count=90)
    emails = sample_inbox(dataset, 50)
    assert {e.expected for e in emails} == {"new_submission", "follow_up", "unrelated"}
    assert any(len(e.submission_references) == 2 for e in emails)
    carried = {ref for e in emails for ref in e.submission_references}
    # Only lines the built-in reader reads come by email; the others arrive as deliveries.
    readable = {"general_liability", "excess", "property"}
    chosen = [s for s in dataset.submissions if s.reference in carried]
    assert len(chosen) == 8 and all(set(s.lines) <= readable for s in chosen)
    lines = {line for s in chosen for line in s.lines}
    assert {"general_liability", "excess", "property"} <= lines


def test_some_generated_claims_are_reopened_and_all_are_reported_after_the_loss() -> None:
    claims = [c for s in generate(as_of=AS_OF, count=200).submissions for c in s.losses]
    assert {c.status for c in claims} == {"open", "closed", "reopened"}
    for claim in claims:
        assert claim.date_of_loss <= claim.date_reported < AS_OF
        assert claim.policy_period_start <= claim.date_of_loss
        if claim.status == "reopened":
            assert claim.reserved > 0


# -- generator 0.6.0: the depth contract's documents ---------------------------------------

BOOK = generate(as_of=AS_OF, count=50)


def _labels(document: RenderedDocument) -> dict[str, object]:
    return {label.field: label.value for label in document.labels}


@pytest.mark.parametrize("index", range(len(BOOK.submissions)))
def test_every_label_of_the_book_is_printed_where_it_says(index: int) -> None:
    """The whole seeded book and its wholesale plants, in rotation: every new table, the
    schedules in both formats, the loss runs that print a year's exposure."""
    submission = BOOK.submissions[index]
    for document in render_documents(BOOK, submission, cycled_variant(index)):
        _check_labels(document)


def test_rotation_covers_both_formats_of_each_schedule() -> None:
    variants = [cycled_variant(i) for i in range(2)]
    assert {v.named_insured_schedule for v in variants} == set(SCHEDULE_FORMATS)
    assert {v.vehicle_schedule for v in variants} == set(SCHEDULE_FORMATS)
    kinds = {
        (d.kind, d.layout)
        for i, s in enumerate(BOOK.submissions)
        for d in render_documents(BOOK, s, cycled_variant(i))
    }
    for kind in ("named_insured_schedule", "vehicle_schedule"):
        assert {layout for k, layout in kinds if k == kind} == set(SCHEDULE_FORMATS)


def test_the_application_shows_exposures_years_and_what_lies_underneath() -> None:
    submission = next(
        s
        for s in BOOK.submissions
        if "workers_compensation" in s.lines and s.underlying and s.exposure_periods
    )
    application = render_documents(BOOK, submission)[0]
    by_field = _labels(application)
    for index, e in enumerate(submission.exposures):
        assert by_field[f"exposures[{index}].line"] == e.line
        assert by_field[f"exposures[{index}].measure"] == e.measure
        if e.amount is None:
            assert f"exposures[{index}].amount" not in by_field  # left blank
        else:
            assert by_field[f"exposures[{index}].amount"] == str(e.amount)
        if e.state:
            assert by_field[f"exposures[{index}].state"] == e.state
    assert any(v == "workers_compensation" for k, v in by_field.items() if k.endswith(".line"))
    for index, p in enumerate(submission.exposure_periods):
        assert by_field[f"exposure_periods[{index}].period_start"] == p.period_start.isoformat()
        assert by_field[f"exposure_periods[{index}].kind"] == p.kind
    for index, u in enumerate(submission.underlying):
        assert by_field[f"underlying[{index}].line"] == u.line
        assert by_field[f"underlying[{index}].limit_each"] == str(u.limit_each)
        assert (f"underlying[{index}].premium" in by_field) == (u.premium is not None)
    excess = submission.requested_coverage.excess
    assert excess is not None
    assert by_field["coverage.excess.attachment_point"] == str(excess.attachment_point)
    office = next(o for b in BOOK.brokers for o in b.offices if o.id == submission.office_id)
    assert by_field["broker.office"] == office.name
    assert by_field["named_insureds[0].name"] == by_field["insured.legal_name"]
    assert by_field["named_insureds[0].relation"] == "first_named"


def test_a_wholesalers_application_names_the_retailer() -> None:
    brokers = {b.id: b for b in BOOK.brokers}
    for submission in BOOK.submissions:
        by_field = _labels(render_documents(BOOK, submission)[0])
        if submission.retail_broker_id is None:
            assert "broker.retailer" not in by_field
        else:
            assert by_field["broker.retailer"] == brokers[submission.retail_broker_id].name


def test_the_statement_of_values_gives_roof_years() -> None:
    given = blank = 0
    for index, submission in enumerate(s for s in BOOK.submissions if "property" in s.lines):
        buildings = [b for loc in submission.locations for b in loc.buildings]
        layout = SOV_FORMATS[index % len(SOV_FORMATS)]
        variant = cycled_variant(0).model_copy(update={"statement_of_values": layout})
        sov = next(
            d for d in render_documents(BOOK, submission, variant)
            if d.kind == "statement_of_values"
        )  # fmt: skip
        by_field = _labels(sov)
        for number, b in enumerate(buildings):
            # A roof year the statement does not give is left blank, with no label.
            assert by_field.get(f"buildings[{number}].roof_year") == b.roof_year
            given += b.roof_year is not None
            blank += b.roof_year is None
    assert given and blank


def test_the_loss_run_gives_valuation_dates_and_a_years_exposure_where_the_carrier_would() -> None:
    from uw_synth.depth import EXPOSURE_ON_LOSS_RUN

    printing = next(
        s for s in BOOK.submissions
        if s.prior_carrier in EXPOSURE_ON_LOSS_RUN and s.exposure_periods and s.loss_periods
    )  # fmt: skip
    silent = next(
        s for s in BOOK.submissions
        if s.prior_carrier not in EXPOSURE_ON_LOSS_RUN and s.exposure_periods
    )  # fmt: skip
    for layout in ("pdf_table", "pdf_detail"):
        variant = cycled_variant(0).model_copy(update={"loss_run": layout})
        loss_run = render_documents(BOOK, printing, variant)[-1]
        by_field = _labels(loss_run)
        valued = [
            k for k in by_field if k.endswith(".valuation_date") and k.startswith("loss_periods[")
        ]
        assert len(valued) == len(printing.loss_periods)
        printed = {
            (
                by_field[f"exposure_periods[{i}].line"],
                by_field[f"exposure_periods[{i}].period_start"],
            )
            for i in range(len(printing.exposure_periods))
            if f"exposure_periods[{i}].line" in by_field
        }
        covered = {(p.line, p.period_start) for p in printing.loss_periods}
        assert printed == {
            (p.line, p.period_start.isoformat())
            for p in printing.exposure_periods
            if (p.line, p.period_start) in covered
        }
        quiet = render_documents(BOOK, silent, variant)[-1]
        assert not [x for x in quiet.labels if x.field.startswith("exposure_periods[")]


@pytest.mark.parametrize("layout", SCHEDULE_FORMATS)
def test_the_schedules_come_with_the_submissions_that_have_them(layout: str) -> None:
    variant = cycled_variant(0).model_copy(
        update={"named_insured_schedule": layout, "vehicle_schedule": layout}
    )
    named = vehicles = 0
    for submission in BOOK.submissions:
        documents = {d.kind: d for d in render_documents(BOOK, submission, variant)}
        assert ("named_insured_schedule" in documents) == submission.named_insured_schedule
        assert ("vehicle_schedule" in documents) == bool(submission.vehicles)
        if submission.named_insured_schedule:
            named += 1
            by_field = _labels(documents["named_insured_schedule"])
            for index, n in enumerate(submission.named_insureds):
                assert by_field[f"named_insureds[{index}].name"] == n.name
                assert by_field[f"named_insureds[{index}].relation"] == n.relation
                assert by_field.get(f"named_insureds[{index}].tax_id") == n.tax_id
        if submission.vehicles:
            vehicles += 1
            by_field = _labels(documents["vehicle_schedule"])
            for index, v in enumerate(submission.vehicles):
                assert by_field[f"vehicle_list[{index}].vin"] == v.vin
                assert by_field[f"vehicle_list[{index}].model_year"] == v.model_year
                assert by_field[f"vehicle_list[{index}].vehicle_type"] == v.vehicle_type
                assert by_field[f"vehicle_list[{index}].make"] == v.make
                assert by_field.get(f"vehicle_list[{index}].model") == v.model
    assert named and vehicles


def test_a_document_is_the_same_for_the_same_submission_in_a_longer_book() -> None:
    longer = generate(as_of=AS_OF, count=91)
    for index in (24, 26, 31, 36):
        first = render_documents(BOOK, BOOK.submissions[index])
        second = render_documents(longer, longer.submissions[index])
        assert [d.data for d in first] == [d.data for d in second]
