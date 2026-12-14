"""Risk analysis: the loss grid, the claims table and its
actions, findings and what is missing, waiting on the broker, and outside data."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from app import clock
from app.enums import (
    ActorType,
    DocumentType,
    EmailLinkRole,
    EmailSource,
    Evidence,
    FactSource,
    FactStatus,
    Line,
    LossStatus,
    OutsideSource,
    OutsideStatus,
    RoleKey,
    RuleSubject,
    Stage,
)
from app.intake import pipeline
from app.models import (
    ActivityEvent,
    Document,
    Fact,
    InboundEmail,
    Loss,
    LossPeriod,
    OutsideDataResult,
    OutsideFinding,
    Submission,
    User,
    WaitingOn,
)
from app.outside import sources
from app.outside.workplace_safety import SOURCE, _answer
from app.risk import ask, outside
from app.risk import findings as risk_findings
from app.risk.grid import loss_grid, policy_years
from app.rules.values import Reader, Subject
from app.triage.score import current_score
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]
EFFECTIVE = date(2027, 1, 1)


def _in_review(db: Session) -> Submission:
    return db.scalars(
        select(Submission)
        .where(
            Submission.stage == Stage.IN_REVIEW,
            ~select(WaitingOn.id)
            .where(WaitingOn.submission_id == Submission.id, WaitingOn.ended_at.is_(None))
            .exists(),
        )
        .order_by(Submission.reference)
        .limit(1)
    ).one()


def _claim(submission: Submission, number: str, line: Line, day: date | None,
           paid: str | None, reserved: str | None) -> Loss:  # fmt: skip
    return Loss(
        id=uuid.uuid4(),
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        claim_number=number,
        line=line,
        date_of_loss=day,
        paid=Decimal(paid) if paid is not None else None,
        reserved=Decimal(reserved) if reserved is not None else None,
        status=LossStatus.CLOSED,
    )


def _period(submission: Submission, line: Line, start: date, end: date) -> LossPeriod:
    return LossPeriod(
        id=uuid.uuid4(),
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        line=line,
        period_start=start,
        period_end=end,
    )


def _history(db: Session, submission: Submission) -> dict[str, Loss]:
    """General liability, effective 1 January 2027: loss runs for 2022 to 2025, none for
    2026. A claim in 2023, two in 2025 (one with no reserve), none in 2024."""
    submission.effective_date = EFFECTIVE
    submission.lines = [Line.GENERAL_LIABILITY.value]
    for loss in list(submission.losses):
        db.delete(loss)
    for period in list(submission.loss_periods):
        db.delete(period)
    db.flush()
    db.expire(submission, ["losses", "loss_periods"])
    for year in (2022, 2023, 2024, 2025):
        db.add(_period(submission, Line.GENERAL_LIABILITY, date(year, 1, 1), date(year + 1, 1, 1)))
    claims = {
        "A": _claim(submission, "GL-A", Line.GENERAL_LIABILITY, date(2023, 3, 3), "1000", "500"),
        "B": _claim(submission, "GL-B", Line.GENERAL_LIABILITY, date(2025, 8, 19), "2000", "0"),
        "C": _claim(submission, "GL-C", Line.GENERAL_LIABILITY, date(2025, 9, 1), "300", None),
    }
    for claim in claims.values():
        db.add(claim)
    db.flush()
    db.expire(submission, ["losses", "loss_periods"])
    return claims


# -- the loss grid -------------------------------------------------------------------------


def test_policy_years_are_the_five_before_the_effective_date() -> None:
    years = policy_years(date(2027, 3, 15))
    assert [y.label for y in years] == [2022, 2023, 2024, 2025, 2026]
    assert years[0].start == date(2022, 3, 15)
    assert years[-1].end == date(2027, 3, 15)
    assert policy_years(date(2028, 2, 29))[0].label == 2023


def test_the_loss_grid_says_zero_no_loss_run_and_unknown(db: Session) -> None:
    submission = _in_review(db)
    _history(db, submission)
    grid = loss_grid(submission)
    assert grid is not None
    cells = grid.out.cells["general_liability"]
    # A year a loss run covers with no claims is zero.
    assert cells["2024"].state == "known"
    assert (cells["2024"].count, cells["2024"].incurred) == (0, Decimal(0))
    # A year no loss run covers says so, never zero.
    assert cells["2026"].state == "no_loss_run"
    assert cells["2026"].count is None and cells["2026"].incurred is None
    assert cells["2023"].incurred == Decimal("1500")
    # A claim with no reserved amount makes the year's totals unknown, not smaller.
    assert cells["2025"].state == "unknown"
    assert cells["2025"].count == 2
    assert cells["2025"].paid == Decimal("2300")
    assert cells["2025"].reserved is None and cells["2025"].incurred is None
    # Five years together: no loss run for one of them.
    assert grid.totals["general_liability"].state == "no_loss_run"


def test_the_loss_grid_counts_open_claims_and_an_unstated_status_is_unknown(
    db: Session,
) -> None:
    submission = _in_review(db)
    claims = _history(db, submission)
    claims["B"].status = LossStatus.OPEN
    claims["C"].status = LossStatus.REOPENED
    db.flush()
    grid = loss_grid(submission)
    assert grid is not None
    cells = grid.out.cells["general_liability"]
    assert (cells["2023"].count, cells["2023"].open) == (1, 0)
    assert (cells["2024"].count, cells["2024"].open) == (0, 0)
    assert (cells["2025"].count, cells["2025"].open) == (2, 2)  # reopened counts as open
    # A claim with no status: the open count is unknown, never zero.
    claims["A"].status = None
    db.flush()
    grid = loss_grid(submission)
    assert grid is not None
    assert (grid.out.cells["general_liability"]["2023"].count,
            grid.out.cells["general_liability"]["2023"].open) == (1, None)  # fmt: skip


def test_an_excluded_claim_leaves_the_totals_and_the_calculated_values_and_stays_listed(
    client: TestClient, sign_in: SignIn, db: Session, person: Callable[[RoleKey], User]
) -> None:
    submission = _in_review(db)
    claims = _history(db, submission)
    db.add(_period(submission, Line.GENERAL_LIABILITY, date(2026, 1, 1), date(2027, 1, 1)))
    db.flush()
    db.expire(submission, ["loss_periods"])

    def five_years() -> tuple[Any, Any]:
        reader = Reader(db, submission, None)
        whole = Subject(RuleSubject.SUBMISSION, submission, None, "The submission", submission.id)
        return (
            reader.read(whole, "claims_5y_count").value,
            reader.read(whole, "incurred_5y_total").value,
        )

    assert five_years() == (3, None)  # GL-C has no reserve: the total is unknown
    headers = sign_in("priya")
    path = f"/api/submissions/{submission.id}/claims/{claims['C'].id}/exclude"
    refused = client.post(path, headers=headers, json={"excluded": True, "reason": " "})
    assert refused.status_code == 409
    assert refused.json()["detail"] == "A reason is required"

    response = client.post(
        path, headers=headers, json={"excluded": True, "reason": "Duplicate of GL-B"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    listed = {c["claim_number"]: c for c in body["claims"]}
    assert listed["GL-C"]["excluded"] is True
    assert listed["GL-C"]["excluded_reason"] == "Duplicate of GL-B"
    assert listed["GL-C"]["excluded_by"] == person(RoleKey.UNDERWRITER).name
    cell = body["grid"]["cells"]["general_liability"]["2025"]
    assert (cell["count"], cell["incurred"], cell["state"]) == (1, "2000.00", "known")
    db.expire_all()
    assert five_years() == (2, Decimal("3500.00"))

    fact = db.scalars(
        select(Fact).where(Fact.subject_id == claims["C"].id, Fact.field == "excluded")
    ).one()
    assert fact.value is True and fact.source_type == FactSource.USER
    assert fact.source_user_id == person(RoleKey.UNDERWRITER).id

    again = client.post(
        path, headers=headers, json={"excluded": False, "reason": "Not a duplicate"}
    )
    assert again.status_code == 200
    db.expire_all()
    assert five_years() == (3, None)
    assert fact.value is False
    events = db.scalars(
        select(ActivityEvent.action).where(ActivityEvent.subject_id == claims["C"].id)
    ).all()
    assert {"claim.excluded", "claim.included"} <= set(events)


def test_a_claim_added_by_hand_has_facts_naming_the_person(
    client: TestClient, sign_in: SignIn, db: Session, person: Callable[[RoleKey], User]
) -> None:
    submission = _in_review(db)
    _history(db, submission)
    headers = sign_in("dexter")
    path = f"/api/submissions/{submission.id}/claims"
    response = client.post(
        path,
        headers=headers,
        json={
            "claim_number": "GL-HAND-1",
            "line": "general_liability",
            "date_of_loss": "2024-06-01",
            "paid": "750",
        },
    )
    assert response.status_code == 200, response.text
    claim = next(c for c in response.json()["claims"] if c["claim_number"] == "GL-HAND-1")
    assert claim["reserved"] is None  # left empty: missing, not zero
    assert claim["source"]["kind"] == "person"
    assert claim["source"]["label"].startswith("Added by ")
    cell = response.json()["grid"]["cells"]["general_liability"]["2024"]
    assert (cell["count"], cell["state"]) == (1, "unknown")
    dexter = person(RoleKey.UNDERWRITING_ASSISTANT)
    facts = db.scalars(select(Fact).where(Fact.subject_id == uuid.UUID(claim["id"]))).all()
    assert {f.field for f in facts} == {"claim_number", "line", "date_of_loss", "paid"}
    assert all(f.source_user_id == dexter.id and f.status == FactStatus.CONFIRMED for f in facts)

    duplicate = client.post(path, headers=headers, json={"claim_number": "gl-hand-1"})
    assert duplicate.status_code == 422
    assert "already" in duplicate.json()["detail"]


def test_the_claims_table_is_searched_and_sorted_by_the_api(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _in_review(db)
    _history(db, submission)
    headers = sign_in("priya")
    path = f"/api/submissions/{submission.id}/losses"
    found = client.get(path, headers=headers, params={"q": "gl-b"}).json()
    assert [c["claim_number"] for c in found["claims"]] == ["GL-B"]
    assert found["total"] == 3
    by_reserve = client.get(path, headers=headers, params={"sort": "reserved", "order": "asc"})
    # A missing amount sorts last either way: it is not zero.
    assert [c["claim_number"] for c in by_reserve.json()["claims"]] == ["GL-B", "GL-A", "GL-C"]
    by_reserve = client.get(path, headers=headers, params={"sort": "reserved", "order": "desc"})
    assert [c["claim_number"] for c in by_reserve.json()["claims"]][-1] == "GL-C"


def test_a_claim_read_from_a_loss_run_names_its_place(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _in_review(db)
    claims = _history(db, submission)
    document = Document(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        type=DocumentType.LOSS_RUN,
        filename="loss-run.pdf",
        content_type="application/pdf",
        storage_key="test/loss-run.pdf",
        size_bytes=1,
        sha256="0" * 64,
    )
    db.add(document)
    db.flush()
    for name, quote in (("claim_number", "GL-B"), ("date_of_loss", "08/19/2025")):
        db.add(
            Fact(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                subject_type="loss",
                subject_id=claims["B"].id,
                field=name,
                value=quote,
                source_type=FactSource.DOCUMENT,
                document_id=document.id,
                provider="builtin",
                evidence=Evidence.VERIFIED,
                page=2,
                quote=quote,
                confidence=Decimal("0.9"),
                status=FactStatus.PROPOSED,
                flags=[],
            )
        )
    db.flush()
    body = client.get(f"/api/submissions/{submission.id}/losses", headers=sign_in("priya"))
    listed = {c["claim_number"]: c for c in body.json()["claims"]}
    source = listed["GL-B"]["source"]
    assert source["kind"] == "document"
    assert source["document_id"] == str(document.id)
    assert (source["page"], source["quote"], source["anchors"]) == (2, "GL-B", ["08/19/2025"])
    assert source["label"] == "loss-run.pdf p2"
    assert listed["GL-B"]["proposed"] == ["claim_number", "date_of_loss"]
    assert listed["GL-A"]["source"]["kind"] == "unknown"


# -- findings, what is missing, documents ------------------------------------------------


def test_what_is_missing_names_states_years_and_documents_for_each_line(db: Session) -> None:
    submission = _in_review(db)
    _history(db, submission)
    submission.lines = [Line.GENERAL_LIABILITY.value, Line.PROPERTY.value]
    submission.dropped_lines = []
    coverage = {k: dict(v) for k, v in (submission.requested_coverage or {}).items()}
    coverage.setdefault("general_liability", {})["governing_state"] = "GA"
    coverage.setdefault("property", {}).pop("governing_state", None)
    submission.requested_coverage = coverage
    for document in db.scalars(select(Document).where(Document.submission_id == submission.id)):
        document.submission_id = None
    db.add(
        Document(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            type=DocumentType.APPLICATION,
            filename="application.pdf",
            content_type="application/pdf",
            storage_key="test/application.pdf",
            size_bytes=1,
            sha256="0" * 64,
        )
    )
    db.flush()
    db.expire(submission, ["losses", "loss_periods"])

    found = risk_findings.findings(
        db, submission, current_score(db, submission), loss_grid(submission)
    )
    missing = {(m.kind, m.label) for m in found.missing}
    assert ("governing_state", "Property: governing state") in missing
    assert ("governing_state", "General liability: governing state") not in missing
    assert ("loss_run_year", "General liability: no loss run for 2026") in missing
    assert ("loss_run_year", "General liability: no loss run for 2024") not in missing
    # Property's loss runs never arrived: every year is missing, and so is the document.
    assert ("loss_run_year", "Property: no loss run for 2022") in missing
    # The list of named insureds is asked for apart (test_exposure.py).
    documents = {m.label for m in found.documents if m.field != "named_insured_schedule"}
    assert documents == {
        "Property: loss runs",
        "Property: statement of values",
    }  # application arrived

    # With no application, it is missing once, for every line.
    for document in db.scalars(select(Document).where(Document.submission_id == submission.id)):
        document.submission_id = None
    db.flush()
    found = risk_findings.findings(
        db, submission, current_score(db, submission), loss_grid(submission)
    )
    assert found.documents[0].label == "Application, for every line asked for"
    displayed = risk_findings.findings(
        db, submission, current_score(db, submission), loss_grid(submission), for_display=True
    )
    assert displayed.documents[0].label == "Application for all requested lines"
    assert displayed.needs_attention == found.needs_attention
    assert len([m for m in found.documents if m.field == "application"]) == 1


def test_dropped_line_leaves_the_missing_list_until_restored(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    submission = _in_review(db)
    _history(db, submission)
    submission.lines = [Line.GENERAL_LIABILITY.value, Line.PROPERTY.value]
    submission.dropped_lines = []
    submission.requested_coverage = {}
    proposed = [
        Fact(subject_type="submission", field="requested_coverage.property.deductible"),
        Fact(subject_type="insured", field="sic_code"),
    ]
    monkeypatch.setattr(risk_findings, "_proposed_read", lambda db, submission: proposed)
    grid = loss_grid(submission)
    assert grid is not None and Line.PROPERTY in grid.out.lines
    before = risk_findings.findings(db, submission, None, grid)
    assert {m.kind for m in before.missing if m.line == Line.PROPERTY} == {
        "governing_state",
        "loss_run_year",
    }
    assert any(m.line == Line.PROPERTY for m in before.documents)
    assert any(m.field == proposed[0].field for m in before.missing)

    submission.dropped_lines = [{"line": Line.PROPERTY.value, "reason": "Placed elsewhere"}]
    after = risk_findings.findings(db, submission, None, grid)
    assert all(m.line != Line.PROPERTY for m in after.missing + after.documents)
    assert all(m.line != Line.PROPERTY for m in ask.missing(db, submission))
    assert any(m.line == Line.GENERAL_LIABILITY for m in after.missing)
    assert [m.field for m in after.missing if m.kind == "proposed_value"] == ["sic_code"]
    assert after.proposed_total == before.proposed_total

    submission.dropped_lines = []
    assert risk_findings.findings(db, submission, None, grid) == before


def test_the_findings_topic_reads_what_triage_found(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _in_review(db)
    score = current_score(db, submission)
    assert score is not None
    body = client.get(f"/api/submissions/{submission.id}/findings", headers=sign_in("ignatius"))
    assert body.status_code == 200, body.text
    data = body.json()
    assert data["triaged"] is True
    assert data["state"] == score.state
    fired = {r["rule_id"] for r in data["rules"] + data["comments"]}
    stored = {e["rule_id"] for row in score.factors["lines"] for e in row["rules"]} | {
        e["rule_id"] for e in score.factors["submission_rules"]
    }
    assert fired == stored
    # Commentary, and the Considered and N/A a line's tier already shows, suggest nothing.
    assert all(c["outcome"] in ("comment", "consider", "na") for c in data["comments"])
    assert all(r["outcome"] not in ("comment", "consider", "na") for r in data["rules"])


# -- waiting on the broker ---------------------------------------------------------------


def test_waiting_on_says_who_for_what_and_by_when_and_a_follow_up_clears_it(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _in_review(db)
    headers = sign_in("priya")
    path = f"/api/submissions/{submission.id}/waiting-on"
    refused = client.post(path, headers=headers, json={"party": "broker", "thing": ""})
    assert refused.status_code == 422
    due = (clock.today(db, submission.organisation_id) + timedelta(days=14)).isoformat()
    marked = client.post(
        path,
        headers=headers,
        json={"party": "broker", "thing": "Loss runs for 2026", "due_on": due},
    )
    assert marked.status_code == 200, marked.text
    assert marked.json()["waiting_reason"] == "Loss runs for 2026"
    names = {a["name"]: a["allowed"] for a in marked.json()["allowed_actions"]}
    assert names.get("set_waiting_on") is True
    view = client.get(path, headers=headers).json()["current"]
    assert view["party"] == "broker" and view["due_on"] == due

    email = InboundEmail(
        organisation_id=submission.organisation_id,
        source=EmailSource.UPLOAD,
        sender="broker@aldergate.example",
        subject="RE: loss runs",
        body="Attached.",
        received_at=datetime.now(UTC),
        storage_key="emails/test.eml",
        size_bytes=1,
        sha256="0" * 64,
    )
    db.add(email)
    db.flush()
    pipeline._link(db, email, submission, EmailLinkRole.FOLLOW_UP)
    db.flush()
    assert submission.waiting_on_broker_since is None

    # Waiting on someone other than the broker: not the broker's tab, and a person clears it.
    client.post(path, headers=headers, json={"party": "manager", "thing": "Authority"})
    assert client.get(path, headers=headers).json()["current"]["party"] == "manager"
    # Setting another replaces it: one wait at a time.
    client.post(path, headers=headers, json={"party": "broker", "thing": "Payroll by state"})
    assert client.get(path, headers=headers).json()["current"]["thing"] == "Payroll by state"
    cleared = client.post(f"{path}/clear", headers=headers, json={"note": "By phone"})
    assert cleared.status_code == 200
    assert cleared.json()["waiting_on_broker_since"] is None
    again = client.post(f"{path}/clear", headers=headers, json={})
    assert again.status_code == 409


# -- outside data ------------------------------------------------------------------------


def test_the_stand_in_is_deterministic_and_registered() -> None:
    assert sources()[OutsideSource.WORKPLACE_SAFETY] == SOURCE
    first = _answer("Larchmere Hotels LLC", "00-1234567", "Savannah", "GA", EFFECTIVE)
    again = _answer("Larchmere Hotels LLC", "00-1234567", "Savannah", "GA", EFFECTIVE)
    assert first == again
    other = _answer("Quillon Freight Inc.", "00-7654321", "Macon", "GA", EFFECTIVE)
    assert other != first or not first["establishments"]
    assert _answer("Unknown insured", None, None, None, EFFECTIVE)["establishments"] == []


def test_every_result_is_synthetic_and_a_hidden_finding_stays_stored(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    # A submission whose insured the stand-in finds with several inspections.
    submission = next(
        s
        for s in db.scalars(
            select(Submission)
            .where(Submission.stage == Stage.IN_REVIEW)
            .order_by(Submission.reference)
        )
        if len(
            _answer(
                s.insured.legal_name,
                s.insured.tax_id,
                s.insured.city,
                s.insured.state,
                s.effective_date or s.received_at.date(),
            ).get("inspections", [])
        )
        >= 1
    )
    headers = sign_in("priya")
    path = f"/api/submissions/{submission.id}/outside/workplace-safety"
    before = client.get(path, headers=headers).json()
    response = client.post(path, headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["synthetic"] is True and body["result"]["synthetic"] is True
    assert body["result"]["status"] == OutsideStatus.RETURNED
    assert body["fetches"] == before["fetches"] + 1
    assert body["requested_by"]
    finding = body["findings"][0]
    assert finding["source_reference"].startswith("WS-")
    assert finding["matched_name"]
    assert finding["occurred_on"]

    hide = f"/api/submissions/{submission.id}/outside/findings/{finding['id']}/hide"
    assert client.post(hide, headers=headers, json={"hidden": True}).status_code == 409
    hidden = client.post(hide, headers=headers, json={"hidden": True, "reason": "Another firm"})
    assert hidden.status_code == 200
    shown = next(f for f in hidden.json()["findings"] if f["id"] == finding["id"])
    assert shown["hidden"] is True and shown["hidden_reason"] == "Another firm"
    stored = db.get(OutsideFinding, uuid.UUID(finding["id"]))
    assert stored is not None and stored.hidden
    assert all(r.synthetic for r in db.scalars(select(OutsideDataResult)))


def test_the_seed_looked_up_the_book_in_review_and_marked_one_waiting(db: Session) -> None:
    in_review = db.scalars(select(Submission).where(Submission.stage == Stage.IN_REVIEW)).all()
    assert in_review
    for submission in in_review:
        assert outside.latest(db, submission, OutsideSource.WORKPLACE_SAFETY) is not None
    waiting = [s for s in in_review if s.waiting_on_broker_since is not None]
    assert len(waiting) == 1
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == waiting[0].id,
            ActivityEvent.action == "submission.waiting_on_broker",
        )
    ).one()
    assert event.actor_type == ActorType.USER


def test_outside_data_is_asked_only_in_review(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = db.scalars(
        select(Submission).where(Submission.stage == Stage.TRIAGED).limit(1)
    ).one()
    response = client.post(
        f"/api/submissions/{submission.id}/outside/workplace-safety", headers=sign_in("priya")
    )
    assert response.status_code == 409


def test_a_claim_with_no_date_of_loss_makes_its_line_unknown_not_smaller(db: Session) -> None:
    submission = _in_review(db)
    _history(db, submission)
    db.add(_period(submission, Line.GENERAL_LIABILITY, date(2026, 1, 1), date(2027, 1, 1)))
    db.add(_claim(submission, "GL-D", Line.GENERAL_LIABILITY, None, "100", "0"))
    db.flush()
    db.expire(submission, ["losses", "loss_periods"])
    grid = loss_grid(submission)
    assert grid is not None
    for year in ("2022", "2023", "2024", "2025", "2026"):
        cell = grid.out.cells["general_liability"][year]
        assert (cell.state, cell.count) == ("unknown", None), year
    assert grid.totals["general_liability"].state == "unknown"
    assert grid.totals["general_liability"].count is None
    assert len(grid.unplaced) == 1


def test_a_claim_added_by_hand_is_not_a_loss_run(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _in_review(db)
    _history(db, submission)
    submission.lines = [Line.GENERAL_LIABILITY.value, Line.EXCESS.value]
    db.flush()
    response = client.post(
        f"/api/submissions/{submission.id}/claims",
        headers=sign_in("priya"),
        json={"claim_number": "XS-HAND-1", "line": "excess", "date_of_loss": "2024-06-01"},
    )
    assert response.status_code == 200, response.text
    db.expire(submission, ["losses", "loss_periods"])
    found = risk_findings.findings(
        db, submission, current_score(db, submission), loss_grid(submission)
    )
    assert "Excess: loss runs" in {m.label for m in found.documents}


def test_the_claims_are_paged_and_searched_by_what_is_on_screen(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _in_review(db)
    _history(db, submission)
    path = f"/api/submissions/{submission.id}/losses"
    headers = sign_in("priya")
    first = client.get(path, headers=headers, params={"page_size": 2}).json()
    assert (len(first["claims"]), first["matched"], first["total"]) == (2, 3, 3)
    second = client.get(path, headers=headers, params={"page_size": 2, "page": 2}).json()
    assert len(second["claims"]) == 1
    by_amount = client.get(path, headers=headers, params={"q": "1,000"}).json()
    assert [c["claim_number"] for c in by_amount["claims"]] == ["GL-A"]
    by_date = client.get(path, headers=headers, params={"q": "Aug 19, 2025"}).json()
    assert [c["claim_number"] for c in by_date["claims"]] == ["GL-B"]
