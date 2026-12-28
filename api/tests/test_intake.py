"""A broker's email becomes a structured submission with no manual keying.

The language model is replaced by a stand-in that answers from the generator's
answer key, so these tests exercise everything the workbench itself does:
capture, storage, routing, the provider interface, the checks and the facts.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import openpyxl
import pytest
from app import storage
from app.enums import (
    DocumentType,
    EmailSource,
    EmailStatus,
    Evidence,
    FactSource,
    FactStatus,
    Line,
    RunStatus,
    Stage,
)
from app.intake import pipeline, reading
from app.models import (
    ActivityEvent,
    Document,
    ExtractionRun,
    Fact,
    InboundEmail,
    Organisation,
    Submission,
    User,
)
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

Upload = Callable[..., dict[str, Any]]
SignIn = Callable[[str], dict[str, str]]


def _submission(db: Session, email: dict[str, Any], index: int = 0) -> Submission:
    return db.get_one(Submission, uuid.UUID(email["submissions"][index]["id"]))


@pytest.mark.parametrize(
    ("received", "year"),
    [
        ("Wed, 16 Dec 2026 17:00:00 +0000", 2026),
        # In UTC it is the new year, and in the office December 31, 19:00 and 23:59.
        ("Fri, 01 Jan 2027 00:00:00 +0000", 2026),
        ("Fri, 01 Jan 2027 04:59:00 +0000", 2026),
        ("Fri, 01 Jan 2027 05:00:00 +0000", 2027),
    ],
)
def test_a_submission_is_numbered_in_the_office_s_year(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox, db: Session, received: str, year: int
) -> None:
    sent = re.sub(rb"(?m)^Date: .*$", f"Date: {received}".encode(), inbox.standard.data, count=1)
    email = upload(inbox.standard.model_copy(update={"data": sent}))
    assert _submission(db, email).reference.startswith(f"SUB-{year}-")


def test_an_email_becomes_a_structured_submission(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox, db: Session
) -> None:
    rendered = inbox.standard
    email = upload(rendered)

    assert email["status"] == "processed", email["attention"]
    assert email["kind"] == "new_submission"
    assert [d["type"] for d in email["documents"]] == [
        "application",
        "loss_run",
        "statement_of_values",
    ]
    assert all(d["latest_run"]["status"] == "succeeded" for d in email["documents"])

    truth, insured = inbox.truth(rendered.submission_references[0])
    submission = _submission(db, email)
    db.refresh(submission)
    assert submission.stage == Stage.EXTRACTED
    assert submission.reference.startswith("SUB-2026-")
    assert submission.broker_id == truth.broker_id
    assert submission.producer_id == truth.producer_id
    assert submission.lines == list(truth.lines)
    assert submission.effective_date == truth.effective_date
    assert submission.expiration_date == truth.expiration_date
    assert submission.prior_carrier == truth.prior_carrier

    # Nothing was keyed: every value below was read from a document.
    assert submission.insured.legal_name == insured.legal_name
    assert submission.insured.tax_id == insured.tax_id
    assert submission.insured.annual_revenue == insured.annual_revenue
    assert submission.insured.street == insured.mailing_address.street
    assert submission.insured.employees == insured.employees
    if truth.requested_coverage.general_liability:
        asked = submission.requested_coverage["general_liability"]
        assert Decimal(asked["each_occurrence"]) == (
            truth.requested_coverage.general_liability.each_occurrence
        )

    assert len(submission.locations) == len(truth.locations)
    for location, expected in zip(submission.locations, truth.locations, strict=True):
        assert location.street == expected.address.street
        assert location.postal_code == expected.address.postal_code
        for building, wanted in zip(location.buildings, expected.buildings, strict=True):
            assert building.construction_type == wanted.construction_type
            assert building.sprinklered == wanted.sprinklered
            assert building.building_value == wanted.building_value
            assert building.contents_value == wanted.contents_value
            assert building.square_feet == wanted.square_feet

    # What the application shows of each exposure lands as one row per line, class, state
    # and measure, with its amount, unknown where the application leaves it blank.
    def key(line: Any, code: Any, state: Any, measure: Any) -> tuple[str, Any, Any, str]:
        return (str(line), code, state, str(measure))

    exposures = {key(e.line, e.class_code, e.state, e.measure): e for e in submission.exposures}
    given = {key(e.line, e.class_code, e.state, e.measure): e for e in truth.exposures}
    assert set(exposures) == set(given)
    for k, wanted_exposure in given.items():
        assert exposures[k].amount == wanted_exposure.amount


def test_loss_runs_arrive_as_claims_with_a_status(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox, db: Session
) -> None:
    # The emails with the most claims, across PDF and spreadsheet loss runs.
    def layout(e: Any) -> str:
        return str(next(d.layout for d in e.documents if d.kind == "loss_run"))

    by_claims = sorted(
        (
            e
            for e in inbox.emails
            if len(e.submission_references) == 1
            and any(d.kind == "loss_run" for d in e.documents)
            and any(d.kind == "application" for d in e.documents)
        ),
        key=lambda e: -len(inbox.truth(e.submission_references[0])[0].losses),
    )
    # The one with the most claims for each loss run layout, then the next ones.
    first = list({layout(e): e for e in reversed(by_claims)}.values())
    with_claims = (first + [e for e in by_claims if e not in first])[:3]
    assert len({layout(e) for e in with_claims}) >= 2
    for rendered in with_claims:
        email = upload(rendered)
        truth, _ = inbox.truth(rendered.submission_references[0])
        assert truth.losses
        submission = _submission(db, email)
        claims = {c.claim_number: c for c in submission.losses}
        assert set(claims) == {c.claim_number for c in truth.losses}
        for wanted in truth.losses:
            claim = claims[wanted.claim_number]
            assert claim.status == wanted.status
            assert claim.line == wanted.line
            assert claim.date_of_loss == wanted.date_of_loss
            assert claim.date_reported == wanted.date_reported
            assert claim.policy_period_start == wanted.policy_period_start
            assert claim.policy_period_end == wanted.policy_period_end
            assert claim.policy_year == wanted.policy_year
            assert claim.paid == wanted.paid
            assert claim.reserved == wanted.reserved
            assert claim.description == wanted.description
            assert claim.carrier == truth.prior_carrier
            assert claim.valuation_date is not None
        loss_run = next(d for d in email["documents"] if d["type"] == "loss_run")
        # The claims were reconciled with the totals the loss run states.
        codes = {f["code"] for f in loss_run["latest_run"]["findings"]}
        assert "totals_disagree" not in codes and "claim_incomplete" not in codes


def test_a_workbook_is_loaded_once_when_stored_and_once_when_read(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rendered = next(
        e
        for e in inbox.emails
        if e.expected == "new_submission"
        and len(e.submission_references) == 1
        and any(d.kind == "loss_run" and d.filename.endswith(".xlsx") for d in e.documents)
    )
    workbooks = {
        hashlib.sha256(d.data).hexdigest()
        for d in rendered.documents
        if d.filename.endswith(".xlsx")
    }
    loads: dict[str, list[str]] = {"stored": [], "read": [], "answer key": []}
    phase = ["stored"]

    def counted(source: Any, **options: Any) -> Any:
        loads[phase[0]].append(hashlib.sha256(source.getvalue()).hexdigest())
        return openpyxl.load_workbook(source, **options)

    process_email = pipeline.process_email

    def processed(db: Session, email: InboundEmail) -> None:
        phase[0] = "read"
        process_email(db, email)

    answer = model.structured

    def answered(*args: Any, **kwargs: Any) -> Any:
        reading_phase, phase[0] = phase[0], "answer key"
        try:
            return answer(*args, **kwargs)
        finally:
            phase[0] = reading_phase

    monkeypatch.setattr(model, "structured", answered)
    monkeypatch.setattr("app.extraction.sheets.load_workbook", counted)
    monkeypatch.setattr(pipeline, "process_email", processed)
    email = upload(rendered)

    assert email["status"] == "processed", email["attention"]
    assert all(d["latest_run"]["status"] == "succeeded" for d in email["documents"])
    assert sorted(loads["stored"]) == sorted(workbooks)
    assert sorted(loads["read"]) == sorted(workbooks)

    from_workbooks = {
        uuid.UUID(d["id"]) for d in email["documents"] if d["format"] == "spreadsheet"
    }
    assert len(from_workbooks) == len(workbooks)
    facts = db.scalars(select(Fact).where(Fact.document_id.in_(from_workbooks))).all()
    assert facts
    assert {f.document_id for f in facts} == from_workbooks
    assert {f.evidence for f in facts} == {Evidence.VERIFIED}

    truth, _ = inbox.truth(rendered.submission_references[0])
    assert truth.losses
    claims = {c.claim_number: c for c in _submission(db, email).losses}
    assert {n: (c.paid, c.reserved, c.date_of_loss) for n, c in claims.items()} == {
        c.claim_number: (c.paid, c.reserved, c.date_of_loss) for c in truth.losses
    }


def test_every_fact_names_its_document_evidence_and_provider(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox, db: Session
) -> None:
    email = upload(inbox.standard)
    submission = _submission(db, email)
    facts = db.scalars(select(Fact).where(Fact.submission_id == submission.id)).all()
    assert len(facts) > 40
    documents = {uuid.UUID(d["id"]) for d in email["documents"]}
    for fact in facts:
        # Facts read from documents have replaced what the email reading proposed,
        # and nothing carries the seed's provider.
        assert fact.source_type == FactSource.DOCUMENT, (fact.subject_type, fact.field)
        assert fact.document_id in documents
        assert fact.provider == "builtin"
        assert fact.provider_version == "1.0.0+answer-key-stand-in"
        assert fact.extraction_run_id is not None
        assert fact.evidence == Evidence.VERIFIED, (fact.source_path, fact.quote)
        assert fact.quote and fact.page
        assert fact.status == FactStatus.PROPOSED
        assert fact.flags == []
    assert any(f.cell for f in facts) or all(d["format"] == "pdf" for d in email["documents"])

    runs = db.scalars(
        select(ExtractionRun).where(ExtractionRun.submission_id == submission.id)
    ).all()
    assert len(runs) == 3
    for run in runs:
        assert run.status == RunStatus.SUCCEEDED
        assert run.provider == "builtin" and run.provider_version
        # The provider's output is kept as it was received.
        assert run.raw_output is not None
        assert run.raw_output["provider"] == "builtin"
        assert len(run.raw_output["values"]) >= run.value_count > 0
        # How sure the reading was: the average of its values' confidence.
        mine = [f.confidence for f in facts if f.extraction_run_id == run.id]
        assert run.confidence is not None and 0 < run.confidence <= 1
        assert run.low_confidence_count == sum(1 for c in mine if c < Decimal("0.7"))


def test_attachments_are_stored_unchanged(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    rendered = inbox.standard
    email = upload(rendered)
    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    assert storage.get_store().get(stored.storage_key) == rendered.data
    assert stored.sha256 == hashlib.sha256(rendered.data).hexdigest()

    originals = {d.filename: d for d in rendered.documents}
    for document in email["documents"]:
        original = originals[document["filename"]]
        response = client.get(
            f"/api/documents/{document['id']}/content", headers=sign_in("ignatius")
        )
        assert response.status_code == 200
        assert response.content == original.data
        assert response.headers["content-type"].startswith(original.content_type)
        row = db.get_one(Document, uuid.UUID(document["id"]))
        assert row.sha256 == hashlib.sha256(original.data).hexdigest()
        assert row.page_count and len(row.pages) == row.page_count


def test_the_same_email_is_stored_once(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox, db: Session
) -> None:
    first = upload(inbox.standard)
    again = upload(inbox.standard)
    assert again["id"] == first["id"]
    count = db.scalar(
        select(func.count())
        .select_from(InboundEmail)
        .where(InboundEmail.id == uuid.UUID(first["id"]))
    )
    assert count == 1
    assert len(again["submissions"]) == 1


def test_work_that_stops_before_it_is_saved_leaves_the_email_as_it_came(
    model: AnswerKeyModel, inbox: Inbox, db: Session
) -> None:
    """An email's whole pass is saved once, by the caller. Stopped before that, the email is
    still "received", and the next pass takes it in as if nothing had happened."""
    rendered = inbox.standard
    truth, _ = inbox.truth(rendered.submission_references[0])
    assert truth.losses
    organisation = db.scalars(select(Organisation)).one()
    email, _ = pipeline.receive_email(db, organisation.id, rendered.data, EmailSource.UPLOAD)
    db.commit()
    counted = (Submission, Fact, ExtractionRun, ActivityEvent)
    before = [db.scalar(select(func.count()).select_from(table)) for table in counted]

    pipeline.process_email(db, email)
    assert email.status == EmailStatus.PROCESSED
    db.rollback()
    db.expire_all()
    assert (email.status, email.links) == (EmailStatus.RECEIVED, [])
    assert [db.scalar(select(func.count()).select_from(table)) for table in counted] == before

    pipeline.process_email(db, email)
    db.commit()
    db.expire_all()
    assert email.status == EmailStatus.PROCESSED
    (link,) = email.links
    taken = link.submission
    assert sorted(d.filename for d in taken.documents) == sorted(
        d.filename for d in rendered.documents
    )
    assert sorted((c.claim_number, c.paid, c.reserved) for c in taken.losses) == sorted(
        (c.claim_number, c.paid, c.reserved) for c in truth.losses
    )


def test_an_unrelated_email_opens_nothing(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox, db: Session
) -> None:
    before = db.scalar(select(func.count()).select_from(Submission))
    email = upload(inbox.one("unrelated", submissions=0))
    assert email["status"] == "unrelated" and email["kind"] == "unrelated"
    assert email["submissions"] == []
    assert db.scalar(select(func.count()).select_from(Submission)) == before


def test_one_email_carrying_two_submissions_is_split(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox, db: Session
) -> None:
    rendered = inbox.one("new_submission", submissions=2)
    email = upload(rendered)
    assert email["status"] == "processed", email["attention"]
    assert len(email["submissions"]) == 2
    names = set()
    for index, reference in enumerate(rendered.submission_references):
        truth, insured = inbox.truth(reference)
        submission = _submission(db, email, index)
        names.add(submission.insured.legal_name)
        assert submission.insured.legal_name == insured.legal_name
        assert submission.stage == Stage.EXTRACTED
        # Each submission got its own three documents and nobody else's.
        assert sorted(d.filename for d in submission.documents) == sorted(
            d.filename for d in rendered.documents if d.submission_reference == reference
        )
        assert len(submission.losses) == len(truth.losses)
    assert len(names) == 2


def test_a_late_document_attaches_and_reworks_only_what_it_affects(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox, db: Session
) -> None:
    first, follow_up = inbox.late_pair
    truth, _ = inbox.truth(first.submission_references[0])

    opened = upload(first)
    submission = _submission(db, opened)
    assert submission.stage == Stage.EXTRACTED
    assert submission.losses == []
    earlier = {
        f.id: (f.value, f.extraction_run_id, f.updated_at)
        for f in db.scalars(select(Fact).where(Fact.submission_id == submission.id))
    }
    runs_before = db.scalar(
        select(func.count())
        .select_from(ExtractionRun)
        .where(ExtractionRun.submission_id == submission.id)
    )
    calls_before = list(model.calls)

    late = upload(follow_up)
    assert late["status"] == "processed", late["attention"]
    assert late["kind"] == "follow_up"
    assert [s["id"] for s in late["submissions"]] == [str(submission.id)]
    assert late["submissions"][0]["role"] == "follow_up"

    # A reply in the same thread needs no model to place it.
    new_calls = model.calls[len(calls_before) :]
    assert "email.read" not in new_calls
    # Only the new document was read: one more run, and the earlier facts are untouched.
    runs_after = db.scalar(
        select(func.count())
        .select_from(ExtractionRun)
        .where(ExtractionRun.submission_id == submission.id)
    )
    assert runs_after == (runs_before or 0) + 1
    assert sum(1 for c in new_calls if c.startswith("extract.") or c == "spreadsheet.map") == 1
    db.expire_all()
    for fact in db.scalars(select(Fact).where(Fact.id.in_(earlier))):
        assert (fact.value, fact.extraction_run_id, fact.updated_at) == earlier[fact.id]

    submission = db.get_one(Submission, submission.id)
    assert len(submission.documents) == 3
    assert {c.claim_number for c in submission.losses} == {c.claim_number for c in truth.losses}
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "submission.document_added",
        )
    ).one()
    assert event.details["reworks"] == [
        "extraction of the new documents",
        "cross-document checks",
    ]


def test_without_a_model_the_email_waits_in_the_queue_and_a_retry_finishes_it(
    upload: Upload,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    use_model: Callable[..., AnswerKeyModel],
) -> None:
    rendered = inbox.standard
    email = upload(rendered)
    # Captured and stored, but not read: nothing is guessed and nothing is dropped.
    assert email["status"] == "needs_review"
    assert {a["code"] for a in email["attention"]} == {"model_unavailable"}
    assert email["submissions"] == []
    assert len(email["documents"]) == 3
    assert all(d["type"] == "unknown" for d in email["documents"])

    queue = client.get(
        "/api/intake/emails", headers=sign_in("dexter"), params={"status": "needs_review"}
    ).json()
    assert queue["needs_review"] == 1
    assert [e["id"] for e in queue["items"]] == [email["id"]]

    use_model()
    retried = client.post(f"/api/intake/emails/{email['id']}/retry", headers=sign_in("dexter"))
    assert retried.status_code == 200
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert done["status"] == "processed", done["attention"]
    assert _submission(db, done).stage == Stage.EXTRACTED


def test_an_unknown_sender_goes_to_a_person_who_names_the_broker(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    rendered = inbox.standard
    truth, insured = inbox.truth(rendered.submission_references[0])
    producer = next(
        p for b in inbox.dataset.brokers for p in b.producers if p.id == truth.producer_id
    )
    stranger = rendered.model_copy(
        update={
            "data": rendered.data.replace(
                producer.email.encode(), b"someone@unknown-agency.example"
            )
        }
    )
    email = upload(stranger)
    assert email["status"] == "needs_review"
    assert [a["code"] for a in email["attention"]] == ["unknown_sender"]
    assert email["submissions"] == []

    # An actuary may read the queue but not resolve it.
    body = {"kind": "new_submission", "broker_id": str(truth.broker_id)}
    url = f"/api/intake/emails/{email['id']}/resolve"
    assert client.post(url, headers=sign_in("ignatius"), json=body).status_code == 403

    assert client.post(url, headers=sign_in("dexter"), json=body).status_code == 200
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert done["status"] == "processed", done["attention"]
    submission = _submission(db, done)
    assert submission.broker_id == truth.broker_id
    assert submission.producer_id is None
    assert submission.insured.legal_name == insured.legal_name
    assert done["reading"]["by"] == "user"


def test_an_unsure_reading_goes_to_the_queue(
    upload: Upload, inbox: Inbox, use_model: Callable[..., AnswerKeyModel], db: Session
) -> None:
    def unsure(task: str, data: dict[str, Any]) -> dict[str, Any]:
        return {**data, "confidence": 0.4} if task == "email.read" else data

    use_model(unsure)
    email = upload(inbox.standard)
    assert email["status"] == "needs_review"
    assert "uncertain_reading" in {a["code"] for a in email["attention"]}
    assert email["submissions"] == []
    # The reading is kept, so the person resolving it sees what was suggested.
    assert email["reading"]["submissions"][0]["insured_name"]


def test_a_document_the_model_cannot_place_waits_for_a_person_to_say_what_it_is(
    upload: Upload,
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    def vague(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "document.classify" and data["type"] == "loss_run":
            return {"type": "other", "confidence": 0.3, "reason": "Unclear table"}
        return data

    use_model(vague)
    email = upload(inbox.standard)
    assert email["status"] == "needs_review"
    assert [a["code"] for a in email["attention"]] == ["unclassified_document"]
    submission = _submission(db, email)
    assert submission.stage == Stage.EXTRACTED  # the other two documents were read
    assert submission.losses == []
    unknown = next(d for d in email["documents"] if d["type"] == "unknown")

    url = f"/api/documents/{unknown['id']}/type"
    assert client.post(url, headers=sign_in("rowan"), json={"type": "loss_run"}).status_code == 403
    response = client.post(url, headers=sign_in("dexter"), json={"type": "loss_run"})
    assert response.status_code == 200
    db.expire_all()
    document = db.get_one(Document, uuid.UUID(unknown["id"]))
    assert document.type == DocumentType.LOSS_RUN
    assert document.classification is not None and document.classification["by"] == "user"
    truth, _ = inbox.truth(inbox.standard.submission_references[0])
    assert len(db.get_one(Submission, submission.id).losses) == len(truth.losses)
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert done["status"] == "processed", done["attention"]
    # The model's own answer stays beside the person's choice (depth contract DP20).
    assert document.classified_as == DocumentType.OTHER
    assert document.type_set_by_user_id == db.scalar(
        select(User.id).where(User.email.startswith("dexter.lindgren"))
    )
    shown = client.get(f"/api/documents/{unknown['id']}", headers=sign_in("dexter")).json()
    assert shown["classified_as"] == "other" and shown["already_read"] is True

    # Read once, it is not read again as another type: a new file is asked for.
    runs = len(document.runs)
    again = client.post(url, headers=sign_in("dexter"), json={"type": "application"})
    assert again.status_code == 409
    assert "upload it again as a new file" in again.json()["detail"]
    db.expire_all()
    document = db.get_one(Document, uuid.UUID(unknown["id"]))
    assert document.type == DocumentType.LOSS_RUN
    assert len(document.runs) == runs


def test_who_may_upload(upload: Upload, model: AnswerKeyModel, inbox: Inbox) -> None:
    for who in ("ignatius", "rowan"):
        upload(inbox.standard, who=who, expect=403)
    upload(inbox.standard, who="priya")


def test_a_file_that_is_not_an_email_is_refused(client: TestClient, sign_in: SignIn) -> None:
    response = client.post(
        "/api/intake/emails",
        headers=sign_in("dexter"),
        files={"file": ("notes.txt", b"just some text\n", "text/plain")},
    )
    assert response.status_code == 422


def test_another_organisations_emails_documents_and_facts_are_invisible(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    email = upload(inbox.standard)
    headers = sign_in("constance")
    submission = _submission(db, email)
    document_id = email["documents"][0]["id"]
    fact = db.scalars(select(Fact).where(Fact.submission_id == submission.id).limit(1)).one()

    other = Organisation(name="Second tenant", slug="second-tenant")
    db.add(other)
    db.flush()
    for table in ("inbound_email", "document", "fact", "submission"):
        db.execute(text(f"UPDATE {table} SET organisation_id = :other"), {"other": other.id})
    db.expire_all()
    db.flush()

    for url in (
        f"/api/intake/emails/{email['id']}",
        f"/api/documents/{document_id}",
        f"/api/documents/{document_id}/content",
        f"/api/submissions/{submission.id}/documents",
        f"/api/submissions/{submission.id}/facts",
    ):
        assert client.get(url, headers=headers).status_code == 404, url
    assert client.post(f"/api/facts/{fact.id}/confirm", headers=headers).status_code == 404
    assert client.get("/api/intake/emails", headers=headers).json()["total"] == 0
    assert db.get_one(InboundEmail, uuid.UUID(email["id"])).status == EmailStatus.PROCESSED


def test_a_person_can_overrule_a_reading_of_unrelated(
    upload: Upload,
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    def wrong(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "email.read":
            return {
                "kind": "unrelated",
                "confidence": 0.9,
                "reason": "Looks like a newsletter",
                "submissions": [],
            }
        return data

    use_model(wrong)
    rendered = inbox.standard
    email = upload(rendered)
    # Read as unrelated: nothing else happens, and the reason is kept for a person to see.
    assert email["status"] == "unrelated" and email["submissions"] == []
    assert email["reading"]["reason"] == "Looks like a newsletter"
    assert all(d["type"] == "unknown" for d in email["documents"])

    url = f"/api/intake/emails/{email['id']}/resolve"
    no_name = client.post(url, headers=sign_in("dexter"), json={"kind": "new_submission"})
    assert no_name.status_code == 422

    _, insured = inbox.truth(rendered.submission_references[0])
    response = client.post(
        url,
        headers=sign_in("dexter"),
        json={"kind": "new_submission", "insured_name": insured.legal_name},
    )
    assert response.status_code == 200, response.text
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert done["status"] == "processed", done["attention"]
    assert done["reading"]["by"] == "user"
    assert done["reading"]["previous"]["kind"] == "unrelated"
    submission = _submission(db, done)
    assert submission.stage == Stage.EXTRACTED
    assert submission.insured.legal_name == insured.legal_name
    assert {d["type"] for d in done["documents"]} == {
        "application",
        "statement_of_values",
        "loss_run",
    }


def test_the_email_reading_names_every_line_its_answer_may_hold() -> None:
    """The instructions list the lines the schema allows, so the model is not told two
    and allowed five (seen on 22 November 2026: two lines on one upload, five on the next)."""
    bullet = next(s for s in reading.EMAIL_SYSTEM.split("\n- ") if s.startswith("lines:"))
    told = bullet.split("from:", 1)[1].strip().rstrip(".").split(", ")
    allowed = reading.EMAIL_SCHEMA["properties"]["submissions"]["items"]["properties"]["lines"]
    assert told == allowed["items"]["enum"] == [line.value for line in Line]
