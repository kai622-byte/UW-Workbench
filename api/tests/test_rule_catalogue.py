"""The fields a rule can test, and a submission's industry type (contract 4.4, P5 to P7)."""

from __future__ import annotations

from app.enums import ConfigKind, Line, RuleSubject, Stage, VersionOrigin, VersionStatus
from app.models import ConfigVersion, IndustryType, SicMapping, Submission
from app.rules import catalogue
from app.rules.industry import Industry, industry_of
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_a_line_field_exists_only_on_its_lines() -> None:
    limit = catalogue.field_for(RuleSubject.LINE, "limit_requested", Line.EXCESS)
    assert limit is not None and limit.kind == "money"
    assert catalogue.field_for(RuleSubject.LINE, "limit_requested", Line.PROPERTY) is None
    assert catalogue.field_for(RuleSubject.LINE, "general_aggregate", Line.EXCESS) is None
    # A rule on every requested line may test only what every line has.
    assert catalogue.field_for(RuleSubject.LINE, "limit_requested") is None
    assert catalogue.field_for(RuleSubject.LINE, "governing_state") is not None


def test_any_record_can_test_the_submission_but_not_another_record() -> None:
    assert catalogue.field_for(RuleSubject.LINE, "industry_type", Line.GENERAL_LIABILITY)
    assert catalogue.field_for(RuleSubject.BUILDING, "industry_type")
    assert catalogue.field_for(RuleSubject.BUILDING, "year_built")
    assert catalogue.field_for(RuleSubject.SUBMISSION, "year_built") is None
    assert catalogue.field_for(RuleSubject.VEHICLE_GROUP, "construction_type") is None
    assert catalogue.field_for(RuleSubject.SUBMISSION, "shoe_size") is None


def test_comparisons_follow_the_type() -> None:
    assert catalogue.BY_KEY["annual_revenue"].takes("greater_than")
    assert not catalogue.BY_KEY["industry_type"].takes("greater_than")
    assert catalogue.BY_KEY["industry_type"].takes("is_one_of")
    assert not catalogue.BY_KEY["sprinklered"].takes("is_one_of")
    assert all(f.takes("is_missing") for f in catalogue.FIELDS)


def _appetite(db: Session, submission: Submission) -> ConfigVersion:
    version = ConfigVersion(
        organisation_id=submission.organisation_id,
        kind=ConfigKind.APPETITE_RULES,
        number=99,
        status=VersionStatus.APPROVED,
        origin=VersionOrigin.SEED,
    )
    db.add(version)
    db.flush()
    db.add(
        IndustryType(
            organisation_id=submission.organisation_id,
            version_id=version.id,
            key="hvac",
            name="HVAC",
            segment="Construction",
        )
    )
    db.add(
        SicMapping(
            organisation_id=submission.organisation_id,
            version_id=version.id,
            sic_code="5715",
            industry_type_key="hvac",
        )
    )
    db.flush()
    return version


def test_the_industry_type_comes_from_the_sic_code_only(db: Session) -> None:
    submission = open_submission(db, Stage.TRIAGED)
    # The seed approves the expected rules (`app.seed.rules`); step it down for this test.
    for seeded in db.scalars(select(ConfigVersion).where(ConfigVersion.status == "approved")):
        seeded.status = VersionStatus.SUPERSEDED
    db.flush()
    assert industry_of(db, submission) == "no_appetite_version"
    _appetite(db, submission)
    submission.insured.sic_code = None
    assert industry_of(db, submission) == "no_sic_code"
    submission.insured.sic_code = "9999"
    assert industry_of(db, submission) == "not_in_mapping"
    submission.insured.sic_code = "5715"
    assert industry_of(db, submission) == Industry("hvac", "HVAC", "Construction")


def open_submission(db: Session, stage: Stage | None = None, index: int = 0) -> Submission:
    """One of the seeded open book's submissions (which stop at "extracted"), moved to
    `stage` for a test that needs a later one."""
    found = db.scalars(
        select(Submission)
        .where(Submission.reference.startswith("SUB-"), Submission.stage == Stage.EXTRACTED)
        .order_by(Submission.reference)
        .offset(index)
        .limit(1)
    ).one()
    if stage is not None:
        found.stage = stage
        db.flush()
    return found
