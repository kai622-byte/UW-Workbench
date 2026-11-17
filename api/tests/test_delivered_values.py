"""An outside delivery's values land through the same checks and writer as a reading."""

from __future__ import annotations

from app.enums import Evidence, FactSource, Stage
from app.extraction.interface import ExtractedValue, ExtractionResult
from app.intake import apply, checks
from app.models import Fact, IngestionDelivery, IngestionSender, Submission, VehicleGroup
from sqlalchemy import select
from sqlalchemy.orm import Session

# The stages the seeded open book's read submissions are in once the stage steps ran.
READ_STAGES = (Stage.EXTRACTED, Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW)


def _delivery(db: Session, submission: Submission) -> IngestionDelivery:
    sender = IngestionSender(
        organisation_id=submission.organisation_id,
        name="Test ingestor",
        product="Ingestor",
        key_prefix="tst_0001",
        key_hash="not-a-real-hash",
    )
    db.add(sender)
    db.flush()
    delivery = IngestionDelivery(
        organisation_id=submission.organisation_id,
        sender_id=sender.id,
        external_id="ext-1",
        product="Ingestor",
        product_version="2.1",
        storage_key="deliveries/ext-1.json",
        sha256="0" * 64,
        submission_id=submission.id,
    )
    db.add(delivery)
    db.flush()
    return delivery


def test_a_delivery_writes_auto_triage_fields_marked_unevidenced(db: Session) -> None:
    # A read submission (wherever the seed's stage steps left it) with no vehicles yet.
    submission = db.scalars(
        select(Submission)
        .where(Submission.stage.in_(READ_STAGES), ~Submission.vehicle_groups.any())
        .order_by(Submission.reference)
    ).first()
    assert submission is not None
    delivery = _delivery(db, submission)
    result = ExtractionResult(
        provider="Ingestor",
        version="2.1",
        values=[
            ExtractedValue(field="submission.lines", value="general liability, auto"),
            ExtractedValue(field="insured.sic_code", value="5715"),
            ExtractedValue(field="coverage.commercial_auto.governing_state", value="GA"),
            ExtractedValue(field="coverage.commercial_auto.liability_limit", value="1,000,000"),
            ExtractedValue(field="vehicles[0].vehicle_type", value="trucks"),
            ExtractedValue(field="vehicles[0].truck_size", value="heavy"),
            ExtractedValue(field="vehicles[0].radius", value="local"),
            ExtractedValue(field="vehicles[0].count", value="6"),
            ExtractedValue(field="vehicles[1].vehicle_type", value="private passenger"),
            ExtractedValue(field="vehicles[1].count", value="3"),
        ],
    )
    values, findings = checks.check_result(None, None, result)
    assert {v.evidence for v in values} == {Evidence.UNEVIDENCED}
    assert [f.code for f in findings] == ["unevidenced"]

    written = apply.apply(db, submission, apply.Source.delivered(delivery), values)
    assert not written.findings
    assert submission.insured.sic_code == "5715"
    assert submission.requested_coverage["commercial_auto"] == {
        "governing_state": "GA",
        "liability_limit": "1000000",
    }
    groups = db.scalars(
        select(VehicleGroup).where(VehicleGroup.submission_id == submission.id)
    ).all()
    assert sorted((g.vehicle_type, g.truck_size, g.count) for g in groups) == [
        ("private_passenger", None, 3),
        ("trucks_tractors_trailers", "heavy", 6),
    ]
    delivered = db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.delivery_id == delivery.id)
    ).all()
    assert delivered and all(
        f.source_type == FactSource.DELIVERY
        and f.provider == "Ingestor"
        and f.provider_version == "2.1"
        and f.evidence == Evidence.UNEVIDENCED
        and f.document_id is None
        for f in delivered
    )


def test_a_delivered_quote_without_its_document_is_not_found(db: Session) -> None:
    result = ExtractionResult(
        provider="Ingestor",
        version="2.1",
        values=[ExtractedValue(field="insured.sic_code", value="5715", page=1, quote="5715")],
    )
    values, findings = checks.check_result(None, None, result)
    assert values[0].evidence == Evidence.NOT_FOUND
    assert "evidence_not_found" in [f.code for f in findings]


def test_a_delivery_fills_an_added_field_and_raises_its_conflicts(db: Session) -> None:
    from app import facts
    from app.enums import CustomFieldOrigin, CustomFieldScope, CustomFieldStatus, CustomFieldType
    from app.models import CustomField

    submission = db.scalars(
        select(Submission).where(Submission.stage.in_(READ_STAGES)).order_by(Submission.reference)
    ).first()
    assert submission is not None
    db.add(
        CustomField(
            organisation_id=submission.organisation_id,
            key="liquor_share",
            label="Share of sales from liquor",
            type=CustomFieldType.NUMBER,
            scope=CustomFieldScope.SUBMISSION,
            status=CustomFieldStatus.ACTIVE,
            origin=CustomFieldOrigin.MANUAL,
        )
    )
    db.flush()
    delivery = _delivery(db, submission)
    name = submission.insured.legal_name
    result = ExtractionResult(
        provider="Ingestor",
        version="2.1",
        values=[
            ExtractedValue(field="custom.liquor_share", value="55"),
            ExtractedValue(field="custom.not_there", value="1"),
            # The insured's name is already held from a document: this one differs.
            ExtractedValue(field="insured.legal_name", value=f"{name} Holdings"),
        ],
    )
    values, findings = checks.check_result(
        None, None, result, lambda path: facts.custom_spec(db, submission.organisation_id, path)
    )
    assert "unknown_field" in [f.code for f in findings]
    apply.apply(db, submission, apply.Source.delivered(delivery), values)
    assert submission.custom_values["liquor_share"] == 55
    conflicts = [a for a in submission.attention if a["code"] == "delivery_conflict"]
    if db.scalar(
        select(Fact).where(
            Fact.subject_id == submission.insured_id,
            Fact.field == "legal_name",
            Fact.delivery_id.is_(None),
        )
    ):
        assert conflicts and conflicts[0]["fields"] == ["insured.legal_name"]
