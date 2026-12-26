"""The depth contract's records (Part 3): what the writer makes of the new fields, the
worked-out values rules read, the rule catalogue's new fields and subjects, and the
playbook's expected flags loading through the same rules loader."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from app import measures, vin
from app.enums import (
    ClassTableSource,
    ConfigKind,
    Decision,
    DocumentType,
    EvaluationTrigger,
    ExposureMeasure,
    GradeKind,
    GuideNoteKind,
    Line,
    NamedInsuredRelation,
    OutsideSource,
    OutsideStatus,
    RuleOrigin,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    Stage,
    VehicleType,
    VehicleUnit,
    VersionOrigin,
    VersionStatus,
)
from app.extraction import fields
from app.extraction.interface import ExtractedValue, ExtractionResult
from app.intake import apply, checks
from app.models import (
    Broker,
    BrokerOffice,
    Building,
    ClassRow,
    ClassTable,
    ConfigVersion,
    Exposure,
    Fact,
    GuideNote,
    IndustryType,
    IngestionDelivery,
    IngestionSender,
    Insured,
    Location,
    LocationGrade,
    NamedInsured,
    OutsideDataResult,
    Rule,
    RuleResult,
    SicMapping,
    Submission,
    UnderlyingPolicy,
    User,
    Vehicle,
    VehicleGroup,
)
from app.rules.check import RuleRefused, RuleSpec, check_rule
from app.rules.evaluate import evaluate
from app.rules.loader import load_rules_file, parse
from app.rules.vocabulary import vocabulary
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_synth.inputs import PLAYBOOK_FLAGS

EFFECTIVE = date(2027, 1, 1)


# -- building blocks ----------------------------------------------------------------------


def _submission(db: Session, lines: list[str], *, sic: str = "1711") -> Submission:
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    insured = Insured(
        organisation_id=broker.organisation_id,
        legal_name=f"Depth test {uuid.uuid4().hex[:6]} LLC",
        sic_code=sic,
        state="TX",
    )
    db.add(insured)
    db.flush()
    submission = Submission(
        organisation_id=broker.organisation_id,
        reference=f"T-{uuid.uuid4().hex[:8]}",
        insured_id=insured.id,
        broker_id=broker.id,
        lines=lines,
        effective_date=EFFECTIVE,
        stage=Stage.EXTRACTED,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
    )
    db.add(submission)
    db.flush()
    db.refresh(submission)
    return submission


def _source(db: Session, submission: Submission) -> apply.Source:
    """An outside delivery to `submission`: values without evidence, as a product sends."""
    sender = IngestionSender(
        organisation_id=submission.organisation_id,
        name="Depth test",
        product="Ingestor",
        key_prefix=f"t{uuid.uuid4().hex[:7]}",
        key_hash="not-a-real-hash",
    )
    db.add(sender)
    db.flush()
    delivery = IngestionDelivery(
        organisation_id=submission.organisation_id,
        sender_id=sender.id,
        external_id=f"ext-{uuid.uuid4().hex[:6]}",
        product="Ingestor",
        product_version="2.1",
        storage_key="deliveries/test.json",
        sha256="0" * 64,
        submission_id=submission.id,
    )
    db.add(delivery)
    db.flush()
    return apply.Source.delivered(delivery)


def _write(db: Session, submission: Submission, values: list[tuple[str, Any]]) -> apply.Applied:
    result = ExtractionResult(
        provider="Test",
        version="1",
        values=[ExtractedValue(field=path, value=value) for path, value in values],
    )
    checked, _ = checks.check_result(None, None, result)
    written = apply.apply(db, submission, _source(db, submission), checked)
    db.flush()
    db.expire(submission)
    return written


def _make_vin(prefix: str, year_code: str, serial: str = "123456") -> str:
    """A well-formed number: eight characters, the check digit, the year code, a plant and
    a serial."""
    body = f"{prefix}0{year_code}A{serial}"
    return body[:8] + vin.check_digit(body) + body[9:]


# -- the identification number ------------------------------------------------------------


def test_a_well_formed_number_gives_its_model_year() -> None:
    number = _make_vin("5ZXTEST1", "L")  # L: 1990 or 2020
    assert vin.is_well_formed(number)
    assert vin.model_year(number, 2027) == 2020
    assert vin.model_year(number, 2019) == 1990
    broken = number[:8] + ("0" if number[8] != "0" else "1") + number[9:]
    assert not vin.is_well_formed(broken)
    assert vin.model_year(broken, 2027) is None


# -- the writer ---------------------------------------------------------------------------


def test_exposures_of_every_line_land_one_row_each_with_unknown_amounts(db: Session) -> None:
    submission = _submission(db, ["general_liability", "workers_compensation"])
    written = _write(
        db,
        submission,
        [
            ("exposures[0].class_code", "GL-1000"),
            ("exposures[0].measure", "sales"),
            ("exposures[0].amount", "4,600,000"),
            ("exposures[1].line", "workers_compensation"),
            ("exposures[1].class_code", "WC-2000"),
            ("exposures[1].state", "TX"),
            ("exposures[1].measure", "payroll"),
            ("exposures[1].amount", "1200000"),
            ("exposures[2].line", "workers_compensation"),
            ("exposures[2].class_code", "WC-2000"),
            ("exposures[2].state", "OK"),
            ("exposures[2].measure", "payroll"),
            ("exposures[3].line", "workers_compensation"),
            ("exposures[3].class_code", "WC-2001"),
        ],
    )
    rows = {(str(e.line), e.class_code, e.state): e for e in submission.exposures}
    # A row with no line is general liability, as an application read before gave none.
    assert rows[("general_liability", "GL-1000", None)].amount == Decimal("4600000")
    assert rows[("workers_compensation", "WC-2000", "TX")].amount == Decimal("1200000")
    # Missing is not zero: the amount stays unknown.
    assert rows[("workers_compensation", "WC-2000", "OK")].amount is None
    # A row that does not say what it is measured by cannot be told apart.
    # The test's class codes are not in the seeded class tables: findings, values kept.
    codes = [f.code for f in written.findings]
    assert "exposure_without_measure" in codes
    assert set(codes) <= {"exposure_without_measure", "class_code_not_in_table"}
    payroll = measures.line_total(submission, Line.WORKERS_COMPENSATION, "payroll")
    assert payroll.value is None and payroll.known == Decimal("1200000") and payroll.unknown == 1


def test_unlike_measures_are_never_added_and_a_removed_row_counts_for_nothing(
    db: Session,
) -> None:
    submission = _submission(db, ["general_liability"])
    for code, measure, amount in (
        ("GL-1", ExposureMeasure.SALES, Decimal(100)),
        ("GL-2", ExposureMeasure.SALES, Decimal(50)),
        ("GL-3", ExposureMeasure.PAYROLL, Decimal(70)),
    ):
        db.add(
            Exposure(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                line=Line.GENERAL_LIABILITY,
                class_code=code,
                measure=measure,
                amount=amount,
            )
        )
    db.flush()
    db.expire(submission)
    assert measures.line_total(submission, Line.GENERAL_LIABILITY, "sales").value == 150
    assert measures.line_total(submission, Line.GENERAL_LIABILITY, "payroll").value == 70
    assert measures.line_total(submission, Line.GENERAL_LIABILITY, "area").value is None
    removed = next(e for e in submission.exposures if e.class_code == "GL-2")
    removed.removed_at = datetime.now(UTC)
    removed.removed_reason = "A duplicate"
    assert measures.line_total(submission, Line.GENERAL_LIABILITY, "sales").value == 100


def test_earlier_years_underlying_and_overlaps(db: Session) -> None:
    submission = _submission(db, ["general_liability", "excess"])
    result = ExtractionResult(
        provider="Test",
        version="1",
        values=[
            ExtractedValue(field=path, value=value)
            for path, value in (
                ("exposure_periods[0].line", "general_liability"),
                ("exposure_periods[0].measure", "sales"),
                ("exposure_periods[0].period_start", "2024-01-01"),
                ("exposure_periods[0].period_end", "2025-01-01"),
                ("exposure_periods[0].amount", "4100000"),
                ("exposure_periods[0].kind", "audited"),
                ("exposure_periods[1].line", "general_liability"),
                ("exposure_periods[1].measure", "sales"),
                ("exposure_periods[1].period_start", "2024-06-01"),
                ("exposure_periods[1].period_end", "2025-06-01"),
                ("exposure_periods[1].amount", "4200000"),
                ("underlying[0].line", "general_liability"),
                ("underlying[0].carrier", "Harbor Mutual"),
                ("underlying[0].limit_each", "1000000"),
                ("underlying[0].premium", "41200"),
                ("coverage.excess.attachment_point", "1000000"),
            )
        ],
    )
    checked, found = checks.check_result(None, None, result)
    assert "exposure_years_overlap" in [f.code for f in found]
    apply.apply(db, submission, _source(db, submission), checked)
    db.flush()
    db.expire(submission)
    assert len(submission.exposure_periods) == 2
    (policy,) = submission.underlying_policies
    # The premium as reported, held and never calculated with.
    assert policy.premium == Decimal("41200") and policy.limit_each == Decimal("1000000")
    assert submission.requested_coverage["excess"]["attachment_point"] == "1000000"


def test_named_insureds_keep_one_first_and_never_guess_a_relation(db: Session) -> None:
    submission = _submission(db, ["general_liability"])
    written = _write(
        db,
        submission,
        [
            ("named_insureds[0].name", submission.insured.legal_name),
            ("named_insureds[1].name", "Depth Subsidiary Co."),
            ("named_insureds[1].relation", "subsidiary"),
            ("named_insureds[2].name", "Someone Unrelated Ltd."),
            ("named_insureds[3].name", "A Second First LLC"),
            ("named_insureds[3].relation", "first_named"),
        ],
    )
    relations = {n.name: n.relation for n in submission.named_insureds}
    assert relations == {
        submission.insured.legal_name: NamedInsuredRelation.FIRST_NAMED,
        "Depth Subsidiary Co.": NamedInsuredRelation.SUBSIDIARY,
    }
    assert sorted(f.code for f in written.findings) == [
        "named_insured_without_relation",
        "second_first_named_insured",
    ]
    assert measures.named_insured_count(submission).value == 2


def test_a_vehicles_model_year_is_read_from_its_number(db: Session) -> None:
    submission = _submission(db, ["commercial_auto"])
    db.add(
        VehicleGroup(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            vehicle_type=VehicleType.TRUCKS_TRACTORS_TRAILERS,
            truck_size="heavy",
            unit=VehicleUnit.TRACTOR,
            count=2,
        )
    )
    db.flush()
    good = _make_vin("5ZXDEPTH", "F")  # 1985 or 2015
    bad = good[:8] + ("0" if good[8] != "0" else "1") + good[9:]
    written = _write(
        db,
        submission,
        [
            ("vehicle_list[0].vin", good),
            ("vehicle_list[0].model_year", "2014"),
            ("vehicle_list[0].vehicle_type", "trucks_tractors_trailers"),
            ("vehicle_list[0].truck_size", "heavy"),
            ("vehicle_list[0].unit", "tractor"),
            ("vehicle_list[0].make", "Kenworth"),
            ("vehicle_list[0].model", "T680"),
            ("vehicle_list[1].vin", bad),
            ("vehicle_list[1].model_year", "2011"),
        ],
    )
    by_vin = {v.vin: v for v in submission.vehicles}
    assert by_vin[good].model_year == 2015  # the number, not the document's 2014
    assert by_vin[good].vehicle_group_id is not None
    assert by_vin[bad].model_year == 2011  # kept, and taken as the document gives it
    assert [f.code for f in written.findings] == ["vin_not_well_formed"]
    assert measures.vehicle_age(by_vin[good], EFFECTIVE).value == 12
    # The make and model as printed, each a fact (depth contract 14); none for the second.
    assert (by_vin[good].make, by_vin[good].model) == ("Kenworth", "T680")
    assert (by_vin[bad].make, by_vin[bad].model) == (None, None)
    held = {
        f.field: f.value for f in db.scalars(select(Fact).where(Fact.subject_id == by_vin[good].id))
    }
    assert held["make"] == "Kenworth" and held["model"] == "T680"
    # Read, not yet confirmed: the Exposure topic marks them as from AI.
    from app.risk import exposure

    listed = exposure.view(db, submission).vehicles
    assert listed is not None
    row = next(v for v in listed.vehicles if v.vin == good)
    assert {"vin", "make", "model"} <= set(row.proposed)


def test_the_office_and_retailer_are_matched_or_left_for_a_person(db: Session) -> None:
    submission = _submission(db, ["general_liability"])
    office = BrokerOffice(
        organisation_id=submission.organisation_id,
        broker_id=submission.broker_id,
        name="Depth office",
        city="Depthville",
        state="TX",
    )
    db.add(office)
    db.flush()
    _write(db, submission, [("broker.office", "Depthville"), ("broker.retailer", "Nobody")])
    assert submission.office_id == office.id
    assert submission.retail_broker_id is None
    assert "retailer_not_matched" in [a["code"] for a in submission.attention]


def test_a_class_code_not_in_the_table_is_a_finding_and_kept(db: Session) -> None:
    submission = _submission(db, ["general_liability"])
    table = ClassTable(
        organisation_id=submission.organisation_id,
        line=Line.GENERAL_LIABILITY,
        name="Test classes",
        source=ClassTableSource.OWN,
        states=["AK"],
        filename="test",
        sha256="0" * 64,
        row_count=1,
        is_current=True,
    )
    db.add(table)
    db.flush()
    db.add(
        ClassRow(
            organisation_id=submission.organisation_id,
            table_id=table.id,
            code="GL-9001",
            description="Test class",
            measure=ExposureMeasure.SALES,
        )
    )
    db.flush()
    written = _write(
        db,
        submission,
        [
            ("exposures[0].class_code", "GL-9001"),
            ("exposures[0].state", "AK"),
            ("exposures[0].measure", "payroll"),
            ("exposures[1].class_code", "GL-9999"),
            ("exposures[1].state", "AK"),
            ("exposures[1].measure", "sales"),
        ],
    )
    assert sorted(f.code for f in written.findings) == [
        "class_code_not_in_table",
        "measure_not_the_class_measure",
    ]
    assert {e.class_code for e in submission.exposures} == {"GL-9001", "GL-9999"}


# -- the schema ----------------------------------------------------------------------------


def test_every_new_record_is_in_the_field_schema() -> None:
    for prefix in ("exposures", "exposure_periods", "underlying", "named_insureds", "broker"):
        assert prefix in fields.GROUPS
    assert fields.parse_path("vehicle_list[0].vin") is not None
    assert fields.parse_path("buildings[0].roof_year") is not None
    assert fields.parse_path("loss_periods[0].valuation_date") is not None
    assert fields.parse_path("coverage.excess.attachment_point") is not None
    assert fields.spec_for_fact("submission", "broker.office") is not None
    assert fields.spec_for_fact("exposure", "amount") is not None
    # A workbook's main table stays the claims for a loss run.
    loss_run = fields.DOCUMENT_GROUPS[DocumentType.LOSS_RUN]
    assert [g for g in loss_run if g.repeated][-1] is fields.CLAIMS


# -- rules on the new records -------------------------------------------------------------


def _version(db: Session, organisation_id: uuid.UUID, kind: ConfigKind) -> ConfigVersion:
    number = 200 + len(db.scalars(select(ConfigVersion.id)).all())
    version = ConfigVersion(
        organisation_id=organisation_id,
        kind=kind,
        number=number,
        status=VersionStatus.SUPERSEDED,
        origin=VersionOrigin.MANUAL,
    )
    db.add(version)
    db.flush()
    if kind == ConfigKind.APPETITE_RULES:
        db.add(
            IndustryType(
                organisation_id=organisation_id,
                version_id=version.id,
                key="hvac",
                name="HVAC",
                segment="Test",
            )
        )
        db.add(
            SicMapping(
                organisation_id=organisation_id,
                version_id=version.id,
                sic_code="1711",
                industry_type_key="hvac",
            )
        )
        db.flush()
    return version


def _rule(
    db: Session,
    version: ConfigVersion,
    applies_to: RuleSubject,
    conditions: list[tuple[str, str, Any]],
    line: Line | None = None,
) -> Rule:
    ordinal = len(db.scalars(select(Rule.id).where(Rule.version_id == version.id)).all()) + 1
    rule = Rule(
        organisation_id=version.organisation_id,
        version_id=version.id,
        ordinal=ordinal,
        name=f"Rule {ordinal}",
        rule_set="Tests",
        applies_to=applies_to,
        line=line,
        conditions=[{"field": f, "is": c, "value": v} for f, c, v in conditions],
        outcome=RuleOutcome.FLAG,
        message="Test",
        origin=RuleOrigin.MANUAL,
        decision=Decision.CONFIRMED,
        decided_by_user_id=db.scalars(select(User.id).limit(1)).one(),
        decided_at=datetime.now(UTC),
    )
    db.add(rule)
    db.flush()
    return rule


def _results(db: Session, submission: Submission, version: ConfigVersion) -> dict[int, Any]:
    db.expire(submission)
    evaluation = evaluate(db, submission, version, EvaluationTrigger.TRIAGE)
    rows = db.execute(
        select(Rule.ordinal, RuleResult)
        .join(Rule, Rule.id == RuleResult.rule_id)
        .where(RuleResult.evaluation_id == evaluation.id)
    ).all()
    return {ordinal: (row.result, row.missing_fields) for ordinal, row in rows}


def test_rules_on_the_new_records_and_worked_out_values(db: Session) -> None:
    submission = _submission(db, ["property", "excess", "commercial_auto"])
    org = submission.organisation_id
    location = Location(
        organisation_id=org,
        submission_id=submission.id,
        number=1,
        street="1 Test St",
        city="Testville",
        state="TX",
        postal_code="75001",
    )
    db.add(location)
    db.flush()
    db.add(
        Building(
            organisation_id=org,
            location_id=location.id,
            number=1,
            roof_year=2001,
            sprinklered=False,
        )
    )
    db.add(
        UnderlyingPolicy(
            organisation_id=org,
            submission_id=submission.id,
            line="commercial_auto",
            carrier="Test",
            limit_each=Decimal(500000),
        )
    )
    db.add(
        NamedInsured(
            organisation_id=org,
            submission_id=submission.id,
            name=submission.insured.legal_name,
            relation=NamedInsuredRelation.FIRST_NAMED,
        )
    )
    group = VehicleGroup(
        organisation_id=org,
        submission_id=submission.id,
        vehicle_type=VehicleType.TRUCKS_TRACTORS_TRAILERS,
        unit=VehicleUnit.TRAILER,
        count=3,
    )
    db.add(group)
    db.add(
        VehicleGroup(
            organisation_id=org,
            submission_id=submission.id,
            vehicle_type=VehicleType.PRIVATE_PASSENGER,
            count=4,
        )
    )
    db.add(
        Vehicle(
            organisation_id=org, submission_id=submission.id, vin="5ZX" + "0" * 14, model_year=2010
        )
    )
    submission.requested_coverage = {"excess": {"attachment_point": "1000000"}}
    result = OutsideDataResult(
        organisation_id=org,
        submission_id=submission.id,
        insured_id=submission.insured_id,
        source=OutsideSource.LOCATION_GRADES,
        connector="test",
        status=OutsideStatus.RETURNED,
        synthetic=True,
    )
    db.add(result)
    db.flush()
    db.add(
        LocationGrade(
            organisation_id=org,
            location_id=location.id,
            result_id=result.id,
            kind=GradeKind.CRIME,
            subject="assault",
            grade="high",
        )
    )
    db.flush()

    version = _version(db, org, ConfigKind.APPETITE_RULES)
    _rule(db, version, RuleSubject.BUILDING, [("roof_age", "greater_than", 20)])
    _rule(db, version, RuleSubject.LINE, [("attachment_point", "less_than", 2000000)], Line.EXCESS)
    _rule(
        db,
        version,
        RuleSubject.UNDERLYING_POLICY,
        [("line", "equals", "commercial_auto"), ("limit_each", "less_than", 1000000)],
    )
    _rule(db, version, RuleSubject.VEHICLE, [("vehicle_age", "greater_than", 12)])
    _rule(
        db,
        version,
        RuleSubject.LINE,
        [("power_units", "equals", 4), ("trailers", "equals", 3)],
        Line.COMMERCIAL_AUTO,
    )
    _rule(db, version, RuleSubject.LOCATION, [("grade_assault", "is_one_of", ["high"])])
    # The same rule about general liability: that line is not requested.
    _rule(
        db,
        version,
        RuleSubject.LOCATION,
        [("grade_assault", "is_one_of", ["high"])],
        Line.GENERAL_LIABILITY,
    )
    _rule(db, version, RuleSubject.LOCATION, [("grade_flood", "equals", "high")])
    _rule(db, version, RuleSubject.SUBMISSION, [("named_insured_count", "equals", 1)])
    _rule(
        db,
        version,
        RuleSubject.LINE,
        [("industry_type", "equals", "hvac"), ("drivers", "greater_than", 2)],
        Line.COMMERCIAL_AUTO,
    )

    found = _results(db, submission, version)
    fired, not_applicable, unknown = (
        RuleResultKind.FIRED,
        RuleResultKind.NOT_APPLICABLE,
        RuleResultKind.COULD_NOT_EVALUATE,
    )
    assert found[1][0] == fired  # roof 26 years old
    assert found[2][0] == fired  # attaches at 1,000,000
    assert found[3][0] == fired  # underlying auto below 1,000,000
    assert found[4][0] == fired  # vehicle 17 years old
    assert found[5][0] == fired  # 4 power units, 3 trailers
    assert found[6][0] == fired  # graded high for assault
    assert found[7][0] == not_applicable
    assert found[8] == (unknown, ["grade_flood"])  # no flood grade: unknown, never "low"
    assert found[9][0] == fired
    assert found[10] == (unknown, ["drivers"])  # no drivers held


def test_a_location_rule_may_name_general_liability_and_nothing_else() -> None:
    from app.rules.catalogue import BY_KEY
    from app.rules.vocabulary import Vocabulary

    vocab = Vocabulary(dict(BY_KEY))
    spec = RuleSpec(
        name="Assault",
        rule_set="Playbook",
        applies_to="location",
        line="general_liability",
        conditions=[("grade_assault", "is_one_of", "high, very_high")],
        outcome="flag",
        message="A premises graded high for assault",
    )
    assert check_rule(vocab, ConfigKind.PLAYBOOK, spec).line == Line.GENERAL_LIABILITY
    with pytest.raises(RuleRefused):
        check_rule(vocab, ConfigKind.PLAYBOOK, replace(spec, line="excess"))
    # A playbook rule only flags or comments.
    with pytest.raises(RuleRefused):
        check_rule(
            vocab,
            ConfigKind.PLAYBOOK,
            replace(spec, outcome="decline"),
        )


def test_the_playbooks_expected_flags_load_as_a_draft(db: Session) -> None:
    content = PLAYBOOK_FLAGS.read_bytes()
    user = db.scalars(select(User).order_by(User.email)).first()
    assert user is not None
    parsed = parse(db, user.organisation_id, ConfigKind.PLAYBOOK, content)
    assert len(parsed.rules) == 35
    assert len(parsed.look_fors) == 59
    assert len(parsed.notes) == 15
    version = load_rules_file(db, user, ConfigKind.PLAYBOOK, content, "playbook-flags.xlsx")
    notes = db.scalars(select(GuideNote).where(GuideNote.version_id == version.id)).all()
    assert sum(1 for n in notes if n.kind == GuideNoteKind.LOOK_FOR) == 59
    outcomes = {r.outcome for r in db.scalars(select(Rule).where(Rule.version_id == version.id))}
    assert outcomes <= {RuleOutcome.FLAG, RuleOutcome.COMMENT}


def test_every_rule_field_of_the_catalogue_is_known_to_the_vocabulary(db: Session) -> None:
    organisation_id = db.scalars(select(Broker.organisation_id).limit(1)).one()
    vocab = vocabulary(db, organisation_id)
    for key in (
        "grade_assault",
        "grade_wildfire",
        "roof_age",
        "vehicle_age",
        "attachment_point",
        "named_insured_count",
        "power_units",
        "limit_each",
        "office",
        "broker_kind",
    ):
        assert key in vocab.fields, key


def test_the_insureds_own_name_gets_a_relation_fact(db: Session) -> None:
    submission = _submission(db, ["general_liability"])
    _write(db, submission, [("named_insureds[0].name", submission.insured.legal_name)])
    (named,) = submission.named_insureds
    relation = db.scalars(
        select(Fact).where(
            Fact.subject_type == "named_insured",
            Fact.subject_id == named.id,
            Fact.field == "relation",
        )
    ).one()
    assert relation.value == "first_named"
    assert "first named insured" in relation.flags[0]


def test_a_removed_building_leaves_the_total_insured_value(db: Session) -> None:
    submission = _submission(db, ["property"])
    location = Location(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        number=1,
        street="1 Test St",
        city="Testville",
        state="TX",
        postal_code="75001",
    )
    db.add(location)
    db.flush()
    for number, value in ((1, Decimal(100)), (2, Decimal(50))):
        db.add(
            Building(
                organisation_id=submission.organisation_id,
                location_id=location.id,
                number=number,
                building_value=value,
                contents_value=Decimal(0),
                business_income_value=Decimal(0),
            )
        )
    db.flush()
    version = _version(db, submission.organisation_id, ConfigKind.APPETITE_RULES)
    _rule(db, version, RuleSubject.SUBMISSION, [("total_insured_value", "greater_than", 120)])
    assert _results(db, submission, version)[1][0] == RuleResultKind.FIRED
    second = db.scalars(
        select(Building).where(Building.number == 2, Building.location_id == location.id)
    ).one()
    second.removed_at = datetime.now(UTC)
    second.removed_reason = "Sold"
    db.flush()
    assert _results(db, submission, version)[1][0] == RuleResultKind.DID_NOT_FIRE


def test_a_factor_row_has_one_shape_for_its_kind(db: Session) -> None:
    from app.models import FactorLoad, FactorRow
    from sqlalchemy.exc import IntegrityError

    organisation_id = db.scalars(select(Broker.organisation_id).limit(1)).one()
    load = FactorLoad(
        organisation_id=organisation_id,
        number=900,
        filename="t.xlsx",
        sha256="0" * 64,
        row_count=1,
        is_current=False,
    )
    db.add(load)
    db.flush()
    bad: list[dict[str, Any]] = [
        {"kind": "loss_trend"},  # no rate
        {"kind": "loss_trend", "annual_rate": Decimal("0.05"), "factor": Decimal(1)},
        {"kind": "exposure_trend", "annual_rate": Decimal("0.03")},  # no measure
        {"kind": "development", "factor": Decimal("1.2")},  # no maturity
    ]
    for row in bad:
        savepoint = db.begin_nested()
        db.add(
            FactorRow(
                organisation_id=organisation_id, load_id=load.id, line="general_liability", **row
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()
        savepoint.rollback()


def test_trucks_and_trailers_of_the_same_size_stay_two_groups(db: Session) -> None:
    submission = _submission(db, ["commercial_auto"])
    _write(
        db,
        submission,
        [
            ("vehicles[0].vehicle_type", "trucks_tractors_trailers"),
            ("vehicles[0].truck_size", "heavy"),
            ("vehicles[0].unit", "tractor"),
            ("vehicles[0].count", "4"),
            ("vehicles[1].vehicle_type", "trucks_tractors_trailers"),
            ("vehicles[1].truck_size", "heavy"),
            ("vehicles[1].unit", "trailer"),
            ("vehicles[1].count", "6"),
        ],
    )
    assert sorted((str(g.unit), g.count) for g in submission.vehicle_groups) == [
        ("tractor", 4),
        ("trailer", 6),
    ]
    assert measures.power_units(submission).value == 4
    assert measures.trailers(submission).value == 6


def test_next_years_model_reads_as_next_year() -> None:
    number = _make_vin("0ZXCUTAF", "V")  # V: 1997 or 2027
    # The writer passes the year after the effective year.
    assert vin.model_year(number, 2026 + 1) == 2027
    assert vin.model_year(number, 2025 + 1) == 1997


def test_reading_the_insureds_name_makes_its_first_named_insured(db: Session) -> None:
    submission = _submission(db, ["general_liability"])
    _write(db, submission, [("insured.legal_name", "Firstnamed Holdings LLC")])
    (named,) = submission.named_insureds
    assert (named.name, named.relation) == ("Firstnamed Holdings LLC", "first_named")


def test_records_of_one_document_that_name_each_other(db: Session) -> None:
    """A document gives everything at once, and some records rest on others it gives: the
    result depends on the order they are written in."""
    submission = _submission(db, ["commercial_auto", "property"])
    number = _make_vin("5ZXTEST2", "V")  # V: 1997 or 2027
    written = _write(
        db,
        submission,
        [
            ("named_insureds[0].name", "Order Holdings LLC"),
            ("insured.legal_name", "Order Holdings LLC"),
            ("vehicle_list[0].vin", number),
            ("vehicle_list[0].vehicle_type", "trucks_tractors_trailers"),
            ("vehicle_list[0].truck_size", "heavy"),
            ("vehicle_list[0].unit", "tractor"),
            ("vehicles[0].vehicle_type", "trucks_tractors_trailers"),
            ("vehicles[0].truck_size", "heavy"),
            ("vehicles[0].unit", "tractor"),
            ("vehicles[0].count", "1"),
            ("submission.effective_date", "2025-07-01"),
            ("exposures[0].measure", "sales"),
            ("exposures[0].amount", "500000"),
            ("exposures[0].location_number", "1"),
            ("exposures[1].measure", "payroll"),
            ("exposures[1].amount", "90000"),
            ("exposures[1].location_number", "2"),
            ("locations[0].number", "1"),
            ("locations[0].street", "1 Order Street"),
            ("buildings[0].location_number", "2"),
            ("buildings[0].building_value", "250000"),
            ("claims[0].description", "No number given"),
            ("loss_periods[0].line", "commercial_auto"),
            ("loss_periods[0].period_start", "2025-01-01"),
            ("loss_periods[0].period_end", "2026-01-01"),
        ],
    )
    # The insured's own name needs no relation; only the claim without a number is left out.
    assert [finding.code for finding in written.findings] == ["claim_without_number"]
    (first_named,) = submission.named_insureds
    assert (first_named.name, first_named.relation) == ("Order Holdings LLC", "first_named")
    (vehicle,) = submission.vehicles
    (group,) = submission.vehicle_groups
    assert vehicle.vehicle_group_id == group.id
    # A policy that starts in 2025, as the document says, covers no 2027 model.
    assert vehicle.model_year == 1997
    premises = {location.number: location.id for location in submission.locations}
    assert set(premises) == {1, 2}
    placed = {str(exposure.measure): exposure.location_id for exposure in submission.exposures}
    # Premises 2 is named only by its building, which is written after the exposures.
    assert placed == {"sales": premises[1], "payroll": None}
    assert [str(period.period_start) for period in submission.loss_periods] == ["2025-01-01"]
