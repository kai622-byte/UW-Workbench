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
        s
        for s in DATASET.submissions
        if s.losses and s.liability_exposures and "property" in s.lines
    )
    variant = Variant(application="plain", statement_of_values="pdf", loss_run="pdf_table")
    application, sov, loss_run = render_documents(DATASET, submission, variant)
    by_field = {label.field: label.value for label in application.labels}
    insured = next(i for i in DATASET.insureds if i.id == submission.insured_id)
    assert by_field["insured.legal_name"] == insured.legal_name
    assert by_field["submission.effective_date"] == submission.effective_date.isoformat()
    assert by_field["submission.lines"] == list(submission.lines)
    assert by_field["exposures[0].exposure_amount"] == str(
        submission.liability_exposures[0].exposure_amount
    )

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
    assert [d.kind for d in first.documents] == ["application", "statement_of_values"]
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
