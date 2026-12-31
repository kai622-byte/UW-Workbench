"""A submission that stays after an email was deleted: what only the deleted email said goes,
what something else says comes back, and what a person decided stays."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from itertools import count
from typing import Any

import pytest
from app import decisions, facts, llm, rows
from app.clearance import engine
from app.enums import (
    ClearanceKind,
    DecisionKind,
    DraftTemplate,
    Evidence,
    FactSource,
    FactStatus,
    FindingStatus,
    OutcomeKind,
    OutcomeSource,
    ReceivedBy,
    RoleKey,
    SpottedFlagStatus,
    Stage,
    WrittenBy,
)
from app.extraction.builtin import loss_runs, spreadsheet
from app.guide import playbook
from app.handoff import snapshot
from app.intake.reading import JUDGED_CONFIDENCE
from app.models import (
    AiCheck,
    AskItem,
    Building,
    ClearanceFinding,
    Document,
    Draft,
    Fact,
    GuidePassage,
    InboundEmail,
    Location,
    Loss,
    LossPeriod,
    NamedInsured,
    Outcome,
    Producer,
    QuoteSnapshot,
    Score,
    SpottedFlag,
    Submission,
    SubmissionSummary,
    User,
)
from app.risk import ask
from app.triage import run as triage
from app.triage.score import current_score
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_sorted_emails import _written

SignIn = Callable[[str], dict[str, str]]
File = tuple[str, str, bytes]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ALDER, BIRCH = "Alder Fabrication LLC", "Birch Haulage Inc"


class Office:
    """Made-up files with their readings in place of a model, and what a person does."""

    model = "stand-in"

    def __init__(self, client: TestClient, db: Session, headers: dict[str, str]) -> None:
        self.client, self.db, self.headers = client, db, headers
        self.said: dict[str, Any] = {}
        self.read: dict[str, tuple[str, dict[str, Any]]] = {}
        self.doubted: set[str] = set()
        self.numbers = count(1)
        self.sender = db.scalars(select(Producer).where(Producer.email.is_not(None))).first()

    # -- the model's part

    def structured(self, *, task: str, parts: list[Any], **_: Any) -> llm.Reply:
        text = "\n".join(p.text for p in parts if p.kind == "text")
        kind, reading = next(
            (found for name, found in self.read.items() if f"File name: {name}" in text),
            ("other", {}),
        )
        data: dict[str, Any] = {
            "email.read": self.said,
            "document.classify": {"type": kind, "confidence": 0.95, "reason": "Its headings"},
            "judge.critical": {
                "verdicts": [
                    {"field": field, "agrees": False, "reason": "Check the first line"}
                    for field in self.doubted
                ]
            },
        }.get(task, reading)
        return llm.Reply(data=json.loads(json.dumps(data)), model=self.model, usage={})

    # -- the files

    def application(self, **said: str) -> File:
        """An application with these values, each path written with `__` for its dots."""
        paths = [path.replace("__", ".") for path in said]
        cells = [
            {"field": path, "sheet": "Sheet", "cell": f"B{row}"}
            for row, path in enumerate(paths, 1)
        ]
        printed = list(zip(paths, said.values(), strict=True))
        return self._file("application", printed, {"cells": cells})

    def table(self, kind: str, *records: dict[str, Any]) -> File:
        """A schedule with a row for each record, one column for each of their fields."""
        names = list(dict.fromkeys(name for record in records for name in record))
        columns = [{"column": chr(65 + n), "field": name} for n, name in enumerate(names)]
        tables = [{"sheet": "Sheet", "header_row": 1, "columns": columns}]
        printed = [names, *([record.get(name) for name in names] for record in records)]
        return self._file(kind, printed, {"tables": tables, "cells": []})

    def values(self, *buildings: dict[str, Any]) -> File:
        first = {"location_number": 1, "building_number": 1}
        return self.table("statement_of_values", *(first | building for building in buildings))

    def _file(self, kind: str, printed: list[Any], reading: dict[str, Any]) -> File:
        name = f"{kind}-{next(self.numbers)}.xlsx"
        self.read[name] = (kind, reading)
        book = Workbook()
        assert book.active is not None
        book.active.title = "Sheet"
        for row in printed:
            book.active.append(list(row))
        data = BytesIO()
        book.save(data)
        return (name, XLSX, data.getvalue())

    # -- the emails

    def opens(self, *files: File, name: str = ALDER, lines: tuple[str, ...] = ("property",),
              effective: str = "2027-02-01", premiums: Any = ()) -> Submission:  # fmt: skip
        """The submission a broker's email opens."""
        entry = {
            "insured_name": name, "lines": list(lines), "effective_date": effective,
            "attachments": [], "existing_reference": "", "expiring_premiums": list(premiums),
        }  # fmt: skip
        email = self._arrives("new_submission", entry, files)
        return self.db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))

    def adds(self, submission: Submission, *files: File) -> uuid.UUID:
        """An email that follows up on `submission`."""
        entry = {
            "insured_name": "", "lines": [], "effective_date": "", "attachments": [],
            "existing_reference": "", "expiring_premiums": [],
        }  # fmt: skip
        unmatched = self._arrives("follow_up", entry, files, uncertain=True)
        email = self.sort(unmatched, kind="follow_up", submission_id=str(submission.id))
        assert [s["id"] for s in email["submissions"]] == [str(submission.id)]
        return uuid.UUID(email["id"])

    def sort(self, email: dict[str, Any], **decision: Any) -> dict[str, Any]:
        assert not email["submissions"]
        response = self.client.post(
            f"/api/intake/emails/{email['id']}/resolve", headers=self.headers, json=decision
        )
        assert response.status_code == 200, response.text
        return self.shown(email["id"])

    def _arrives(
        self,
        kind: str,
        entry: dict[str, Any] | list[dict[str, Any]],
        files: Any,
        *,
        uncertain: bool = False,
    ) -> dict[str, Any]:
        self.said = {
            "kind": kind, "confidence": 0.15 if uncertain else 0.95,
            "reason": "It says so", "submissions": entry if isinstance(entry, list) else [entry]
        }  # fmt: skip
        assert self.sender is not None
        number = next(self.numbers)
        raw = _written(str(self.sender.email), f"{kind} {number}", *files)
        raw = raw.replace(b"10:00:00", f"10:{number:02d}:00".encode())  # one after the other
        sent = self.client.post(
            "/api/intake/emails",
            headers=self.headers,
            files={"file": ("m.eml", raw, "message/rfc822")},
        )
        assert sent.status_code == 201, sent.text
        return self.shown(sent.json()["id"])

    def shown(self, email: Any) -> dict[str, Any]:
        self.db.expire_all()
        found = self.client.get(f"/api/intake/emails/{email}", headers=self.headers)
        assert found.status_code == 200, found.text
        return found.json()  # type: ignore[no-any-return]

    def told(self, email: uuid.UUID) -> dict[str, Any]:
        """What the confirmation says of the submission that stays."""
        (submission,) = self.shown(email)["deletion"]["submissions_changed"]
        return submission  # type: ignore[no-any-return]

    def deletes(self, email: uuid.UUID) -> None:
        self.db.commit()
        done = self.client.post(
            f"/api/intake/emails/{email}/delete",
            headers=self.headers,
            json={"reason": "It belongs to another client"},
        )
        assert done.status_code == 200, done.text
        self.db.expire_all()

    # -- the person

    def corrects(self, submission: Submission, field: str, value: Any) -> None:
        done = self.client.post(
            f"/api/facts/{self.fact(submission, field).id}/override",
            headers=self.headers,
            json={"value": value, "reason": "The broker said so"},
        )
        assert done.status_code == 200, done.text
        self.db.expire_all()

    def confirms(self, submission: Submission, field: str) -> None:
        done = self.client.post(
            f"/api/facts/{self.fact(submission, field).id}/confirm", headers=self.headers
        )
        assert done.status_code == 200, done.text
        self.db.expire_all()

    # -- what is on the submission

    def page(self, submission: Submission, suffix: str = "") -> dict[str, Any]:
        response = self.client.get(
            f"/api/submissions/{submission.id}{suffix}", headers=self.headers
        )
        assert response.status_code == 200, response.text
        return response.json()  # type: ignore[no-any-return]

    def log(self, submission: Submission) -> list[dict[str, Any]]:
        found = self.client.get(f"/api/submissions/{submission.id}/activity", headers=self.headers)
        return found.json()  # type: ignore[no-any-return]

    def facts(self, submission: Submission) -> dict[str, Fact]:
        found = self.db.scalars(select(Fact).where(Fact.submission_id == submission.id))
        return {f.field: f for f in found}

    def fact(self, submission: Submission, field: str) -> Fact:
        return self.facts(submission)[field]

    def buildings(self, submission: Submission) -> dict[tuple[int, int], Building]:
        found = self.db.scalars(
            select(Building).join(Location).where(Location.submission_id == submission.id)
        )
        return {(b.location.number, b.number): b for b in found}


@pytest.fixture
def office(
    client: TestClient, db: Session, sign_in: SignIn, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Office]:
    made = Office(client, db, sign_in("dexter"))
    monkeypatch.setattr(llm, "get_client", lambda: made)
    yield made


LIMIT = "requested_coverage.excess.limit"


# -- the insured and the submission ---------------------------------------------------------


def test_what_only_the_deleted_email_said_goes_and_the_first_email_counts_again(
    office: Office,
) -> None:
    premiums = [{"line": "property", "amount": "$48,000"}]
    submission = office.opens(premiums=premiums)
    before = {k: (f.value, f.provider) for k, f in office.facts(submission).items()}
    added = office.adds(
        submission,
        office.application(
            insured__legal_name=BIRCH,
            insured__tax_id="00-4417302",
            submission__lines="General Liability",
            submission__effective_date="2027-05-05",
            coverage__excess__limit="$5,000,000",
        ),
    )
    submission = office.db.get_one(Submission, submission.id)
    assert (submission.insured.legal_name, submission.effective_date) == (BIRCH, date(2027, 5, 5))
    assert submission.lines == ["general_liability", "excess"]

    office.deletes(added)
    submission = office.db.get_one(Submission, submission.id)
    page = office.page(submission)
    assert page["insured"]["legal_name"] == ALDER
    assert page["insured"]["tax_id"] is None
    assert page["effective_date"] == "2027-02-01"
    assert page["lines"] == ["property"]
    assert (submission.lines, submission.effective_date) == (["property"], date(2027, 2, 1))
    assert submission.requested_coverage == {"property": {"expiring_premium": "48000"}}
    assert {k: (f.value, f.provider) for k, f in office.facts(submission).items()} == before


@pytest.mark.parametrize("named_by", ["a document that stays", "the first email", "nothing"])
def test_the_confirmation_says_what_the_submission_is_called_then(
    office: Office, named_by: str
) -> None:
    submission = office.opens(name=ALDER if named_by == "the first email" else "")
    added = office.adds(submission, office.application(insured__legal_name=BIRCH))
    if named_by == "a document that stays":
        office.adds(submission, office.application(insured__legal_name=ALDER))
    told = office.told(added)
    assert told["insured_name"] == BIRCH
    assert told["name_after"] == ("Unknown insured" if named_by == "nothing" else ALDER)
    office.deletes(added)
    assert office.db.get_one(Submission, submission.id).insured.legal_name == told["name_after"]


def test_no_document_on_the_email_can_supply_the_name_afterwards(office: Office) -> None:
    submission = office.opens(name=ALDER)
    added = office.adds(
        submission,
        office.application(insured__legal_name=BIRCH),
        office.application(insured__legal_name="Elm Works, Inc."),
    )
    assert office.told(added)["name_after"] == ALDER
    office.deletes(added)
    assert office.page(submission)["insured"]["legal_name"] == ALDER


def test_the_confirmation_names_no_name_where_it_stays(office: Office) -> None:
    submission = office.opens(name="")
    added = office.adds(submission, office.application(insured__legal_name=BIRCH))
    office.corrects(submission, "legal_name", ALDER)
    assert (office.told(added)["insured_name"], office.told(added)["name_after"]) == (ALDER, None)
    other = office.adds(submission, office.values({"building_value": 500_000}))
    assert office.told(other)["name_after"] is None


def test_with_no_other_name_the_insured_is_unknown_and_a_person_can_name_it(
    office: Office,
) -> None:
    submission = office.opens(name="", lines=())
    added = office.adds(submission, office.application(insured__legal_name=BIRCH))
    office.deletes(added)

    submission = office.db.get_one(Submission, submission.id)
    assert submission.insured.legal_name == engine.INTAKE_PLACEHOLDER_NAME
    assert engine.missing_minimum(office.db, submission)[0] == "named insured"
    office.corrects(submission, "legal_name", ALDER)
    assert office.db.get_one(Submission, submission.id).insured.legal_name == ALDER


@pytest.mark.parametrize("limit_only", [False, True])
def test_lines_only_the_deleted_email_gave_are_assumed_again(
    office: Office, limit_only: bool
) -> None:
    submission = office.opens(lines=())
    assert "lines_assumed" in str(submission.attention)
    application = (
        office.application(coverage__excess__limit="$5,000,000")
        if limit_only
        else office.application(submission__lines="Workers Compensation")
    )
    added = office.adds(submission, application)
    assert office.page(submission)["lines"] == (
        ["general_liability", "excess"] if limit_only else ["workers_compensation"]
    )
    office.deletes(added)
    page = office.page(submission)
    assert page["lines"] == ["general_liability"]
    assert [a["code"] for a in page["attention"]].count("lines_assumed") == 1
    assert "lines" not in office.facts(submission)


def test_every_value_a_person_corrected_on_the_insured_or_the_submission_stays(
    office: Office,
) -> None:
    submission = office.opens()
    added = office.adds(
        submission,
        office.application(
            insured__legal_name=BIRCH,
            insured__tax_id="00-4417302",
            submission__lines="General Liability",
            submission__effective_date="2027-05-05",
            coverage__excess__limit="$5,000,000",
        ),
    )
    corrected = {
        "legal_name": "Alder Fabrication of Dover LLC",
        "tax_id": "00-1234567",
        "lines": ["workers_compensation", "property"],
        "effective_date": "2027-06-01",
        LIMIT: "2000000",
    }
    for field, value in corrected.items():
        office.corrects(submission, field, value)
    # Corrected and then put back to what the document says: a person typed that too.
    office.corrects(submission, "tax_id", "00-4417302")
    who = office.fact(submission, "tax_id").reviewed_by_user_id
    office.deletes(added)

    submission = office.db.get_one(Submission, submission.id)
    page = {f["field"]: f for f in office.page(submission, "/facts")["facts"]}
    assert {k: page[k]["value"] for k in corrected} == corrected | {"tax_id": "00-4417302"}
    held = office.facts(submission)
    assert {k: held[k].value for k in corrected} == corrected | {"tax_id": "00-4417302"}
    for field in corrected:
        fact = held[field]
        assert (fact.source_type, fact.source_user_id) == (FactSource.USER, who), field
        assert (fact.status, fact.document_id) == (FactStatus.CONFIRMED, None)
        # Nothing of the deleted document stays with it.
        assert (fact.quote, fact.cell, fact.original_value, fact.source_path) == (None,) * 4
    assert submission.insured.legal_name == "Alder Fabrication of Dover LLC"
    assert submission.insured.tax_id == "00-4417302"
    assert submission.lines == ["workers_compensation", "property"]
    assert submission.effective_date == date(2027, 6, 1)


def test_a_value_a_person_only_confirmed_goes_with_its_document(office: Office) -> None:
    submission = office.opens()
    added = office.adds(submission, office.application(insured__tax_id="00-4417302"))
    office.confirms(submission, "tax_id")
    office.deletes(added)
    assert office.db.get_one(Submission, submission.id).insured.tax_id is None
    assert "tax_id" not in office.facts(submission)


# -- the documents that stay ------------------------------------------------------------------


def test_two_documents_that_stay_and_differ_are_a_conflict_not_a_choice(office: Office) -> None:
    submission = office.opens()
    added = office.adds(submission, office.values({"building_value": 500_000}))
    office.adds(submission, office.values({"building_value": 700_000}))
    office.adds(submission, office.values({"building_value": 900_000}))
    office.deletes(added)

    building = office.buildings(submission)[1, 1]
    fact = office.fact(submission, "building_value")
    assert (building.building_value, fact.value) == (Decimal(700_000), "700000")
    second, third = sorted(
        (d for d in office.db.get_one(Submission, submission.id).documents),
        key=lambda d: d.created_at,
    )
    assert fact.document_id == second.id
    assert [f for f in fact.flags if f.endswith("says 900000")]
    assert third.filename in str(fact.flags)


def test_a_value_a_person_typed_or_confirmed_is_not_replaced_by_a_document_that_stays(
    office: Office,
) -> None:
    submission = office.opens()
    added = office.adds(
        submission,
        office.values({"building_value": 500_000, "year_built": 1980, "stories": 2}),
    )
    office.adds(
        submission,
        office.values({"building_value": 700_000, "year_built": 1990, "contents_value": 40_000}),
    )
    office.corrects(submission, "building_value", 650_000)
    office.confirms(submission, "contents_value")
    office.deletes(added)

    building = office.buildings(submission)[1, 1]
    assert building.building_value == Decimal(650_000)
    typed, confirmed = (office.fact(submission, f) for f in ("building_value", "contents_value"))
    assert (typed.value, typed.source_type) == ("650000", FactSource.USER)
    assert [f for f in typed.flags if f.endswith("says 700000")]
    assert (confirmed.value, confirmed.status) == ("40000", FactStatus.CONFIRMED)
    # The rest is what the document that stays says, or unknown.
    assert (building.year_built, building.stories) == (1990, None)
    assert "stories" not in office.facts(submission)


def test_a_building_only_the_deleted_email_listed_goes_with_the_correction_on_it(
    office: Office,
) -> None:
    submission = office.opens(office.values({"building_value": 500_000}))
    added = office.adds(
        submission,
        office.values(
            {"building_value": 500_000, "stories": 3},
            {"location_number": 2, "building_value": 1, "year_built": 1980},
        ),
    )
    office.corrects(submission, "year_built", 1995)
    office.corrects(submission, "stories", 4)
    assert office.told(added)["reviewed"] == 1
    office.deletes(added)

    (building,) = office.buildings(submission).values()
    assert (building.location.number, building.stories) == (1, 4)
    assert office.fact(submission, "stories").source_type == FactSource.USER
    assert {f.subject_id for f in _of_buildings(office, submission)} == {building.id}


def _of_buildings(office: Office, submission: Submission) -> list[Fact]:
    return list(
        office.db.scalars(
            select(Fact).where(Fact.submission_id == submission.id, Fact.subject_type == "building")
        )
    )


def test_the_confirmation_counts_what_a_person_confirmed(office: Office) -> None:
    submission = office.opens(office.values({"building_value": 500_000}))
    added = office.adds(
        submission, office.values({"building_value": 500_000, "stories": 3, "year_built": 1980})
    )
    assert office.told(added)["reviewed"] == 0
    for field in ("stories", "year_built", "building_value"):
        office.confirms(submission, field)  # the last one was read from the first email
    assert office.told(added)["reviewed"] == 2


def test_a_premises_stays_with_a_building_another_document_lists(office: Office) -> None:
    address = {"street": "1 Lamp St", "city": "Dover", "state": "DE", "postal_code": "19901"}
    submission = office.opens()
    added = office.adds(submission, office.values({**address, "building_value": 500_000}))
    office.adds(submission, office.values({"building_number": 2, "building_value": 40_000}))
    office.deletes(added)

    (building,) = office.buildings(submission).values()
    assert len(office.page(submission)["locations"]) == 1
    assert (building.number, building.building_value) == (2, Decimal(40_000))
    # Nobody gives the address any more: it is not given, never the deleted one.
    assert (building.location.street, building.location.state) == ("", "")


def test_what_was_worked_out_from_a_value_goes_with_it(office: Office) -> None:
    claim = {"claim_number": "GL-1", "line": "general_liability"}
    submission = office.opens(office.table("loss_run", claim))
    added = office.adds(
        submission,
        office.table("loss_run", {**claim, "policy_period_start": "2024-02-01", "paid": 900}),
    )
    (loss,) = office.db.scalars(select(Loss).where(Loss.submission_id == submission.id)).all()
    assert (loss.policy_year, loss.paid) == (2024, Decimal(900))
    office.deletes(added)
    (loss,) = office.db.scalars(select(Loss).where(Loss.submission_id == submission.id)).all()
    assert (loss.policy_period_start, loss.policy_year, loss.paid) == (None, None, None)


def test_a_doubt_of_the_second_reading_comes_back_with_the_value(office: Office) -> None:
    submission = office.opens()
    added = office.adds(submission, office.application(insured__legal_name=BIRCH))
    office.doubted.add("insured.legal_name")
    staying = office.adds(submission, office.application(insured__legal_name=ALDER))
    findings = office.shown(staying)["documents"][0]["latest_run"]["findings"]
    (doubt,) = [f["message"] for f in findings if f["code"] == "judge_disagrees"]
    office.deletes(added)
    name = office.fact(submission, "legal_name")
    assert (name.value, name.flags, name.confidence) == (
        ALDER,
        [doubt],
        Decimal(str(JUDGED_CONFIDENCE)),
    )


def test_the_first_named_insured_is_the_one_a_document_that_stays_names(office: Office) -> None:
    submission = office.opens()
    added = office.adds(submission, office.application(insured__legal_name=BIRCH))
    office.adds(submission, office.application(insured__legal_name=ALDER))
    assert _named(office, submission) == {BIRCH: False}
    office.deletes(added)
    assert _named(office, submission) == {ALDER: False}


def test_an_added_field_and_the_office_go_with_the_deleted_email(office: Office) -> None:
    submission = office.opens()
    own = submission.office_id
    added = office.adds(submission, office.application(insured__tax_id="00-4417302"))
    submission = office.db.get_one(Submission, submission.id)
    given = office.fact(submission, "tax_id")
    submission.office_id = None
    facts.set_custom_value(submission, "custom.forklifts", 4)
    for field, value in (("custom.forklifts", 4), ("broker.office", "Wilmington")):
        read = {c.key: getattr(given, c.key) for c in Fact.__table__.columns}
        about = {"id": uuid.uuid4(), "subject_type": "submission", "subject_id": submission.id}
        office.db.add(Fact(**read | about | {"field": field, "value": value}))
    office.deletes(added)
    submission = office.db.get_one(Submission, submission.id)
    assert (submission.custom_values["forklifts"], submission.office_id) == (None, own)


# -- a row a person removed --------------------------------------------------------------------


def _named(office: Office, submission: Submission) -> dict[str, bool]:
    """The named insureds, and whether a person removed each."""
    found = office.db.scalars(
        select(NamedInsured).where(NamedInsured.submission_id == submission.id)
    )
    return {n.name: n.removed for n in found}


SUBSIDIARY = {"name": "Depth Subsidiary Co.", "relation": "subsidiary", "state": "DE"}


@pytest.fixture
def with_a_removed_name(office: Office, person: Callable[..., User]) -> Submission:
    """A submission whose schedule named a company that a person has removed since."""
    schedule = office.table("named_insured_schedule", SUBSIDIARY)
    submission = office.opens(schedule)
    row = office.db.scalars(
        select(NamedInsured).where(NamedInsured.submission_id == submission.id)
    ).one()
    user = person(RoleKey.UNDERWRITER)
    rows.remove(office.db, submission, "named_insureds", row, user, "Sold in 2025")
    office.db.commit()
    return submission


def test_a_named_insured_a_person_removed_stays_removed_when_listed_again(
    office: Office, with_a_removed_name: Submission
) -> None:
    submission = with_a_removed_name
    other = {"name": "New Leaf LLC", "relation": "subsidiary", "state": "PA"}
    added = office.adds(submission, office.table("named_insured_schedule", SUBSIDIARY, other))
    assert _named(office, submission) == {"Depth Subsidiary Co.": True, "New Leaf LLC": False}
    (document,) = office.shown(added)["documents"]
    (told,) = [
        f for f in document["latest_run"]["findings"] if f["code"] == "removed_named_insured"
    ]
    assert told["message"] == (
        "Depth Subsidiary Co. is listed, but a person removed it from this submission: it stays "
        'removed unless somebody restores it under "Named insureds"'
    )
    office.deletes(added)
    assert _named(office, submission) == {"Depth Subsidiary Co.": True}


def test_a_removed_row_stays_removed_when_the_first_document_that_listed_it_goes(
    office: Office, person: Callable[..., User]
) -> None:
    submission = office.opens()
    added = office.adds(submission, office.values({"building_value": 500_000}))
    office.adds(submission, office.values({"building_value": 500_000}))
    building = office.buildings(submission)[1, 1]
    user = person(RoleKey.UNDERWRITER)
    rows.remove(office.db, submission, "buildings", building, user, "Torn down")
    office.deletes(added)
    (left,) = office.buildings(submission).values()
    assert (left.id, left.removed) == (building.id, True)
    assert left.building_value == Decimal(500_000)


# -- clearance, the decisions and the score --------------------------------------------------


def _with_the_same_tax_id(office: Office) -> tuple[Submission, uuid.UUID]:
    """A submission, matched to another client by an email that brought that client's
    application; returns it with that email."""
    office.opens(office.application(insured__legal_name=BIRCH, insured__tax_id="00-4417302"))
    submission = office.opens()
    added = office.adds(
        submission,
        office.application(insured__legal_name=BIRCH, insured__tax_id="00-4417302"),
    )
    submission = office.db.get_one(Submission, submission.id)
    engine.run(office.db, submission)
    assert submission.insured.same_as_insured_id is not None
    return submission, added


def _matches(office: Office, submission: Submission) -> list[ClearanceFinding]:
    return list(
        office.db.scalars(
            select(ClearanceFinding).where(
                ClearanceFinding.submission_id == submission.id,
                ClearanceFinding.kind == ClearanceKind.SAME_INSURED,
            )
        )
    )


def test_a_match_that_rested_on_the_deleted_tax_id_is_undone(office: Office) -> None:
    submission, added = _with_the_same_tax_id(office)
    office.deletes(added)
    submission = office.db.get_one(Submission, submission.id)
    engine.run(office.db, submission)
    assert submission.insured.same_as_insured_id is None
    assert _matches(office, submission) == []
    assert engine.same_insured_all(office.db, submission) == []
    log = office.log(submission)
    assert "Clearance match withdrawn: the tax ID is no longer the same" in [
        entry["summary"] for entry in log
    ]


def test_a_match_a_person_made_stays(office: Office) -> None:
    submission, added = _with_the_same_tax_id(office)
    (finding,) = _matches(office, submission)
    finding.resolved_by_user_id = office.db.scalars(select(User.id)).first()
    office.deletes(added)
    submission = office.db.get_one(Submission, submission.id)
    engine.run(office.db, submission)
    assert submission.insured.same_as_insured_id is not None
    assert [f.status for f in _matches(office, submission)] == [FindingStatus.RESOLVED]


def test_a_corrected_tax_id_undoes_the_match_too(office: Office) -> None:
    submission, _ = _with_the_same_tax_id(office)
    office.corrects(submission, "tax_id", "00-7654321")
    submission = office.db.get_one(Submission, submission.id)
    engine.run(office.db, submission)
    assert submission.insured.same_as_insured_id is None
    # The same name and another tax ID: a person is asked, nothing is matched by itself.
    assert [f.resolution for f in _matches(office, submission)] == [None]


def test_a_decision_is_no_longer_in_doubt_once_its_value_is_back(office: Office) -> None:
    submission = office.opens()
    reads = [
        ("insured", submission.insured_id, "legal_name"),
        ("insured", submission.insured_id, "tax_id"),
        ("submission", submission.id, "effective_date"),
    ]
    decisions.record_basis(office.db, submission, DecisionKind.CLEARANCE, reads)
    added = office.adds(
        submission, office.application(insured__legal_name=BIRCH, insured__tax_id="00-4417302")
    )

    def in_doubt() -> list[str]:
        noted = office.db.get_one(Submission, submission.id).attention
        return [a["fields"][0] for a in noted if a["code"] == "decision_may_not_hold"]

    assert sorted(in_doubt()) == ["legal_name", "tax_id"]
    office.deletes(added)
    assert in_doubt() == []


Flagged = Callable[[], tuple[Submission, uuid.UUID]]


@pytest.fixture
def flagged(office: Office) -> Flagged:
    """A scored submission, one of whose red flags was spotted in a report of a later email."""

    def make() -> tuple[Submission, uuid.UUID]:
        db = office.db
        submission = office.opens(office.values({"building_value": 500_000}))
        submission.stage = Stage.CLEARED
        triage.triage(db, submission)
        before = _red(db, submission)
        added = office.adds(submission, office.table("other", {"note": "Frayed wiring"}))
        submission = db.get_one(Submission, submission.id)
        report = next(d for d in submission.documents if d.filename.startswith("other"))
        version = playbook.current(db, submission.organisation_id)
        assert version is not None
        for passage in db.scalars(
            select(GuidePassage).where(GuidePassage.version_id == version.id)
        ).all():
            flag = SpottedFlag(
                organisation_id=submission.organisation_id, submission_id=submission.id,
                version_id=version.id, passage_id=passage.id, document_id=report.id, page=1,
                quote="Frayed wiring", evidence=Evidence.VERIFIED, statement="Old wiring",
                model="stand-in", prompt_version="playbook-spot-1", is_current=True,
                status=SpottedFlagStatus.RECORDED,
            )  # fmt: skip
            db.add(flag)
            db.flush()
            triage.rerun_kept(db, submission)
            if _red(db, submission) > before:
                return submission, added
            db.delete(flag)
        raise AssertionError("No passage of the playbook gives a red flag")

    return make


def _red(db: Session, submission: Submission) -> int:
    score = current_score(db, submission)
    assert score is not None
    return int(score.factors["flags"]["red"])


def _deleted(office: Office, submission: Submission) -> str:
    (entry,) = [e for e in office.log(submission) if e["action"] == "email.deleted"]
    return str(entry["summary"])


SAID = "Deleted a received email and the documents it added; "


def test_a_flag_found_in_the_deleted_document_no_longer_counts(
    office: Office, flagged: Flagged
) -> None:
    submission, added = flagged()
    before = _red(office.db, submission)
    assert office.told(added)["score"] == "again"
    office.deletes(added)
    submission = office.db.get_one(Submission, submission.id)
    assert _red(office.db, submission) == before - 1
    assert "triage.scored" in [entry["action"] for entry in office.log(submission)[:3]]
    assert _deleted(office, submission) == SAID + "the score is worked out again without them"


@pytest.fixture
def written(office: Office, person: Callable[..., User]) -> Callable[..., AiCheck]:
    """What the workbench wrote about a submission, with an AI check, finished or at work."""

    def make(submission: Submission, *, finished: bool = True) -> AiCheck:
        about = {"organisation_id": submission.organisation_id, "submission_id": submission.id}
        now = datetime.now(UTC)
        check = AiCheck(
            **about, started_by_user_id=person(RoleKey.UNDERWRITER).id, started_at=now,
            finished_at=now if finished else None, inputs={}, seen_version=submission.version,
            parts={"property": {"run_id": str(uuid.uuid4())}, "summary": {"state": "done"}},
            flags_before={"red": 0}, flags_after={"red": 1},
        )  # fmt: skip
        words = {"opening": [{"text": f"{BIRCH} hauls freight.", "cites": []}]}
        office.db.add_all(
            [
                check,
                SubmissionSummary(**about, sections=words, model="stand-in", prompt_version="1"),
                Draft(
                    **about, template=DraftTemplate.MISSING_INFORMATION, body=f"To {BIRCH}",
                    written_by=WrittenBy.CODE,
                ),
            ]
        )  # fmt: skip
        office.db.commit()
        return check

    return make


@pytest.mark.parametrize("ended", [Stage.READY_FOR_RATING, Stage.DECLINED, Stage.WITHDRAWN])
def test_a_decided_submission_keeps_its_stage_and_score(
    office: Office, flagged: Flagged, written: Callable[..., AiCheck], ended: Stage
) -> None:
    submission, added = flagged()
    office.adds(submission, office.application(insured__legal_name=ALDER))
    submission = office.db.get_one(Submission, submission.id)
    check = written(submission).id
    assert office.told(added)["written"] == ["summary", "all drafts", "AI check"]
    submission = office.db.get_one(Submission, submission.id)
    submission.stage = ended
    scores = select(Score.id).where(Score.submission_id == submission.id)
    before, red = set(office.db.scalars(scores)), _red(office.db, submission)
    told = office.told(added)
    # The check stays with the score it explains.
    assert (told["score"], told["written"]) == ("stays", ["summary", "all drafts"])
    office.deletes(added)
    submission = office.db.get_one(Submission, submission.id)
    assert (submission.stage, submission.insured.legal_name) == (ended, ALDER)
    assert set(office.db.scalars(scores)) == before
    assert _red(office.db, submission) == red
    assert (
        _deleted(office, submission) == SAID + "the stage and the score stay as they were decided"
    )
    view = office.client.get(
        f"/api/submissions/{submission.id}/ai-check", headers=office.headers
    ).json()
    assert (view["id"], view["gap"], view["red"]) == (str(check), None, red)
    states = {part["part"]: part["state"] for part in view["parts"]}
    assert (states["property"], states["summary"]) == ("deleted", "deleted")


@pytest.mark.parametrize("stage", [Stage.IN_REVIEW, Stage.READY_FOR_RATING])
def test_a_check_still_at_work_goes_so_that_it_writes_nothing_afterwards(
    office: Office, flagged: Flagged, written: Callable[..., AiCheck], stage: Stage
) -> None:
    submission, added = flagged()
    submission.stage = stage
    key = written(submission, finished=False).id
    office.deletes(added)
    assert office.db.get(AiCheck, key) is None


def test_no_stored_score_quotes_the_deleted_document(
    office: Office, flagged: Flagged, person: Callable[..., User]
) -> None:
    submission, added = flagged()
    submission.stage = Stage.READY_FOR_RATING
    outcome = Outcome(
        organisation_id=submission.organisation_id, submission_id=submission.id,
        kind=OutcomeKind.QUOTED, occurred_on=date(2026, 12, 16), source=OutcomeSource.PERSON,
        recorded_by_user_id=person(RoleKey.UNDERWRITER).id,
    )  # fmt: skip
    office.db.add(outcome)
    office.db.flush()
    known = snapshot.take(office.db, submission, outcome, reconstructed=False)
    scores = select(Score).where(Score.submission_id == submission.id)
    stored = [s.factors for s in office.db.scalars(scores)] + [known.known["score"]["factors"]]
    points = [[f["points"] for f in factors["playbook_flags"]] for factors in stored]
    assert "Old wiring" in str(stored) and "Frayed wiring" in str(stored)
    office.deletes(added)

    kept = office.db.get_one(QuoteSnapshot, known.id).known["score"]["factors"]
    stored = [s.factors for s in office.db.scalars(scores)] + [kept]
    assert "Old wiring" not in str(stored) and "Frayed wiring" not in str(stored)
    assert [[f["points"] for f in factors["playbook_flags"]] for factors in stored] == points
    (reason,) = [r["text"] for r in kept["reasons"] if "deleted" in r["text"]]
    assert reason.startswith("Red flag from a document that was deleted (playbook passage ")


def test_a_note_on_an_office_only_the_deleted_email_named_goes_with_it(office: Office) -> None:
    submission = office.opens()
    added = office.adds(
        submission, office.application(broker__office="Depthville", broker__retailer="Nobody")
    )
    notes = {a["message"] for a in office.page(submission)["attention"]}
    assert "The broker's office is given as Depthville, which matches none of its offices" in notes
    assert "The retail broker is given as Nobody, which matches no single known broker" in notes
    office.deletes(added)
    kept = office.page(submission)["attention"]
    assert not any(a["code"] in {"office_not_matched", "retailer_not_matched"} for a in kept)


@pytest.mark.parametrize("legacy", [False, True])
def test_a_name_a_person_typed_when_sorting_the_email_comes_back_as_theirs(
    office: Office, legacy: bool
) -> None:
    entry = {
        "insured_name": "Alder",
        "lines": ["property"],
        "effective_date": "2027-02-01",
        "attachments": [],
        "existing_reference": "",
        "expiring_premiums": [],
    }
    email = office._arrives("new_submission", entry, [], uncertain=True)
    sorted_email = office.sort(email, kind="new_submission", insured_name=ALDER)
    submission = office.db.get_one(Submission, uuid.UUID(sorted_email["submissions"][0]["id"]))
    original = office.db.get_one(InboundEmail, uuid.UUID(email["id"]))
    if legacy:
        assert original.reading
        earlier = dict(original.reading["submissions"][0])
        del earlier["given"]
        original.reading = {**original.reading, "submissions": [earlier]}
        office.db.commit()
    added = office.adds(
        submission,
        office.application(
            insured__legal_name=BIRCH,
            submission__lines="General Liability",
            submission__effective_date="2027-03-04",
        ),
    )
    assert office.page(submission)["insured"]["legal_name"] == BIRCH
    office.deletes(added)
    restored = {f["field"]: f for f in office.page(submission, "/facts")["facts"]}
    assert restored["legal_name"]["value"] == ALDER
    assert office.fact(submission, "legal_name").source_user_id == original.uploaded_by_user_id
    for field in ("lines", "effective_date"):
        assert restored[field]["source_type"] == ("user" if legacy else "provider")


def test_deleting_two_emails_in_turn_leaves_only_the_papers_that_stay(office: Office) -> None:
    submission = office.opens()
    first = office.adds(submission, office.application(insured__legal_name=BIRCH))
    second = office.adds(submission, office.application(insured__legal_name="Elm Inc"))
    office.deletes(first)
    assert office.page(submission)["insured"]["legal_name"] == "Elm Inc"
    office.deletes(second)
    assert office.page(submission)["insured"]["legal_name"] == ALDER


def test_an_odd_cell_does_not_prevent_the_other_values_coming_back(office: Office) -> None:
    submission = office.opens()
    added = office.adds(
        submission, office.values({"building_value": 300, "sprinklered": "Yes", "year_built": 1990})
    )
    office.adds(
        submission, office.values({"building_value": 600, "sprinklered": "-", "year_built": "?"})
    )
    office.deletes(added)
    (location,) = office.page(submission)["locations"]
    (building,) = location["buildings"]
    assert Decimal(building["building_value"]) == Decimal(600)
    assert (building["sprinklered"], building["year_built"]) == (None, None)


def test_a_limit_that_stays_still_adds_excess_to_the_lines(office: Office) -> None:
    submission = office.opens(office.application(coverage__excess__limit="$2,000,000"))
    added = office.adds(submission, office.application(submission__lines="General Liability"))
    office.deletes(added)
    assert set(office.page(submission)["lines"]) == {"property", "excess"}


def test_a_surviving_application_keeps_its_own_note_on_the_broker(office: Office) -> None:
    submission = office.opens()
    added = office.adds(submission, office.application(broker__office="Deptford"))
    office.adds(submission, office.application(broker__office="Depthville"))
    office.deletes(added)
    notes = [
        a["message"]
        for a in office.page(submission)["attention"]
        if a["code"] == "office_not_matched"
    ]
    assert notes == [
        "The broker's office is given as Depthville, which matches none of its offices"
    ]


def test_the_same_vehicle_no_longer_has_a_year_nobody_gives(office: Office) -> None:
    vehicle = {"vin": "VAN1", "make": "Ford"}
    submission = office.opens()
    added = office.adds(
        submission, office.table("vehicle_schedule", {**vehicle, "model_year": 2020})
    )
    office.adds(submission, office.table("vehicle_schedule", {"vin": "VAN-1", "model": "Transit"}))
    (before,) = office.page(submission)["vehicles"]
    assert before["model_year"] == 2020
    office.deletes(added)
    (after,) = office.page(submission)["vehicles"]
    assert (after["vin"], after["model"], after["make"]) == ("VAN1", "Transit", None)
    assert (after["model_year"], after["model_year_from"]) == (None, None)


def test_only_the_claim_listed_again_gets_its_other_amount(office: Office) -> None:
    submission = office.opens()
    claim = {"claim_number": "A-1", "line": "property", "paid": 10}
    added = office.adds(submission, office.table("loss_run", claim))
    office.adds(
        submission,
        office.table("loss_run", {**claim, "paid": 20}, {"claim_number": "A-2", "paid": 30}),
    )
    other = next(c.id for c in submission.losses if c.claim_number == "A-2")
    office.deletes(added)
    kept = {c["claim_number"]: c for c in office.page(submission)["losses"]}
    assert Decimal(kept["A-1"]["paid"]) == 20
    assert kept["A-2"]["id"] == str(other)


@pytest.mark.parametrize("change", ["none", "documents", "playbook", "second look"])
def test_the_handed_off_check_covers_only_documents_it_read(
    office: Office,
    sign_in: SignIn,
    agent_replay: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    change: str,
    person: Callable[[RoleKey], User],
) -> None:
    from app.ai_check import coverage
    from test_ai_check import Model, Page, _labels, _new_playbook
    from uw_evals.agent_replay import skill_files

    office.headers = sign_in("constance")
    application = office.application(
        insured__sic_code="6517",
        insured__street="48 Wren Hollow",
        insured__city="Canton",
        insured__state="OH",
        insured__postal_code="44702",
    )
    submission = office.opens(application, lines=("general_liability",))
    root = f"/api/submissions/{submission.id}"

    def action(path: str) -> None:
        response = office.client.post(root + path, headers=office.headers, json={})
        assert response.is_success, response.text

    engine.run(office.db, submission)
    triage.triage(office.db, submission)
    action("/triage/move-to-review")
    added = office.adds(submission, office.table("other", {"note": "An assault on the premises"}))
    skill_files(office.db)
    agent_replay("main.json")
    page = Page(office.client, office.headers, submission)
    monkeypatch.setattr(llm, "status", lambda: "configured")
    with monkeypatch.context() as patch:
        model = Model()
        patch.setattr(llm, "get_client", lambda: model)
        pressed = page.press()
        assert pressed.status_code == 202, pressed.text
    before = page.view()
    assert before["gap"] is None and before["red"] == 1, before
    (flag,) = office.client.get(root + "/flags", headers=office.headers).json()["flags"]
    action(f"/flags/{flag['id']}/confirm")
    action("/endorsements/run-again")
    if change == "playbook":
        _new_playbook(office.db, submission, person)
        office.db.commit()
        _labels(page, "playbook")
    action("/hand-off")
    gap = "playbook" if change == "playbook" else None
    _labels(page, gap)
    if change == "documents":
        gap = "documents"
        office.adds(submission, office.table("other", {"note": "Additional information"}))
    if change == "second look":
        (check,) = coverage.checks_of(office.db, submission)
        check.seen_playbook_id = check.seen_appetite_id = None
    office.deletes(added)

    _labels(page, gap)
    from unittest.mock import patch as observe

    with observe.object(coverage, "settle", wraps=coverage.settle) as settle:
        after = page.view()
        if change == "second look":
            settle.assert_not_called()
    assert after["red"] == 1 and after["undecided"] == 0
    assert after["before_first"] == before["before_first"] and after["after"] == before["after"]
    assert page.states()["playbook"] == ("missing" if gap else "done")


def test_reply_without_attachments_keeps_the_whole_file(
    office: Office, flagged: Flagged, written: Callable[..., AiCheck]
) -> None:
    submission, _ = flagged()
    reply = office.adds(submission)
    check = written(submission).id
    before = office.page(submission, "/facts")
    score = current_score(office.db, submission)
    assert score is not None
    key = score.id
    preview = office.shown(reply)["deletion"]
    office.deletes(reply)
    assert office.db.get(AiCheck, check) is not None
    for model in (SubmissionSummary, Draft):
        assert office.db.scalar(select(model.id).where(model.submission_id == submission.id))
    kept = current_score(office.db, submission)
    assert kept is not None and kept.id == key
    assert office.page(submission, "/facts") == before
    assert preview["submissions_changed"] == []
    assert _deleted(office, submission) == "Deleted a received email"


def test_working_check_is_named_before_deleting_its_documents(
    office: Office, flagged: Flagged, written: Callable[..., AiCheck]
) -> None:
    submission, added = flagged()
    submission.stage = Stage.READY_FOR_RATING
    written(submission, finished=False)
    assert "AI check" in office.told(added)["written"]
    office.deletes(added)


def test_one_reply_on_several_files_records_each_decision(office: Office) -> None:
    first = office.opens(office.values({"year_built": 1994}))
    second = office.opens(office.values({"year_built": 1980}), name=BIRCH)
    files = [office.values({"stories": n}) for n in (1, 2)]
    entries = [
        {
            "insured_name": s.insured.legal_name,
            "lines": [],
            "effective_date": "",
            "existing_reference": s.reference,
            "attachments": [f[0]],
            "expiring_premiums": [],
        }
        for s, f in zip((first, second), files, strict=True)
    ]
    email = office._arrives("follow_up", entries, files)
    assert len(email["submissions"]) == 2
    first.stage, second.stage = Stage.IN_REVIEW, Stage.READY_FOR_RATING
    office.db.commit()
    versions = [s.version for s in (first, second)]
    office.deletes(uuid.UUID(email["id"]))
    assert _deleted(office, first) == SAID + "the score is worked out again without them"
    assert _deleted(office, second) == SAID + "the stage and the score stay as they were decided"
    assert all(s.version > old for s, old in zip((first, second), versions, strict=True))


def test_scoring_follows_once_when_a_building_goes(
    office: Office, flagged: Flagged, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import listeners

    submission, _ = flagged()
    added = office.adds(submission, office.values({"location_number": 2, "year_built": 1999}))
    pending: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "run", pending.append)
    before = sum(e["action"] == "triage.scored" for e in office.log(submission))
    office.deletes(added)
    for job in pending:
        if job.target == "app.triage.run:on_facts":
            listeners.resolve(job.target)(office.db, submission, job.payload)
    assert sum(e["action"] == "triage.scored" for e in office.log(submission)) == before + 1


def test_the_confirmation_gets_the_readings_together(office: Office) -> None:
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    submission = office.opens(*(office.application(insured__city=f"City {n}") for n in range(5)))
    added = office.adds(submission, office.application(insured__legal_name=BIRCH))
    statements = []

    def capture(conn: Any, cursor: Any, sql: str, *args: Any) -> None:
        if "FROM extraction_run" in sql:
            statements.append(sql)

    event.listen(Engine, "before_cursor_execute", capture)
    try:
        assert office.told(added)["name_after"] == ALDER
    finally:
        event.remove(Engine, "before_cursor_execute", capture)
    assert len(statements) <= 2, statements


@pytest.mark.parametrize("general", [False, True])
def test_an_exposure_keeps_its_premises_when_the_address_goes(
    office: Office, general: bool
) -> None:
    submission = office.opens()
    added = office.adds(submission, office.values({"street": "2 Alder Road", "stories": 2}))
    values = {
        "exposures[0].location_number": "1",
        "exposures[0].measure": "sales",
        "exposures[0].amount": "250",
    }
    if general:
        values.update({"exposures[1].measure": "sales", "exposures[1].amount": "600"})
    other = office.adds(submission, office.application(**values))
    (location,) = submission.locations
    key = location.id
    assert {e.location_id for e in submission.exposures if e.location_id} == {key}
    office.deletes(added)
    assert len(office.page(submission)["locations"]) == 1
    assert submission.locations[0].street == ""
    assert {e.location_id for e in submission.exposures if e.location_id} == {key}
    assert len(submission.exposures) == 1 + general
    office.deletes(other)
    assert office.page(submission)["locations"] == []


@pytest.mark.parametrize("field", ["street", "city", "state", "postal_code"])
def test_a_premises_loses_its_position_with_an_address_part(office: Office, field: str) -> None:
    address = {"street": "5 Light Road", "city": "Dover", "state": "DE", "postal_code": "19901"}
    part = address.pop(field)
    submission = office.opens(office.values({**address, "stories": 3}))
    added = office.adds(submission, office.values({field: part}))
    (loc,) = submission.locations
    assert getattr(loc, field) == part
    loc.latitude, loc.longitude, loc.county = 39.15, -75.52, "Kent"
    office.deletes(added)
    assert office.page(submission)["locations"][0][field] == ""
    assert all(v is None for v in (loc.latitude, loc.longitude, loc.county, loc.geog))


@pytest.mark.parametrize("street", ["1 Elm Road", "5 Light Road"])
def test_a_position_belongs_to_one_address(office: Office, street: str) -> None:
    submission = office.opens()
    added = office.adds(submission, office.values({"street": "5 Light Road"}))
    office.adds(submission, office.values({"street": street, "stories": 3}))
    (loc,) = submission.locations
    loc.latitude, loc.longitude, loc.county = 39.15, -75.52, "Kent"
    office.deletes(added)
    assert office.page(submission)["locations"][0]["street"] == street
    expected = (39.15, -75.52, "Kent") if street == "5 Light Road" else (None, None, None)
    assert (loc.latitude, loc.longitude, loc.county) == expected


def test_an_earlier_year_goes_back_to_unstated(office: Office) -> None:
    row = {
        "line": "general_liability",
        "measure": "sales",
        "period_start": "2025-01-01",
        "period_end": "2026-01-01",
        "amount": "75000",
    }

    def year(**extra: str) -> File:
        return office.application(
            **{f"exposure_periods[0].{k}": v for k, v in (row | extra).items()}
        )

    submission = office.opens(year())
    added = office.adds(submission, year(kind="audited"))
    (held,) = submission.exposure_periods
    assert held.kind == "audited"
    office.deletes(added)
    assert held.kind == "not_stated"
    assert "kind" not in office.facts(submission)


def test_broker_matches_are_reset_before_an_unmatched_reading(office: Office) -> None:
    from app.models import Broker, BrokerOffice

    submission = office.opens()
    original = submission.office_id
    other = BrokerOffice(
        organisation_id=submission.organisation_id,
        broker_id=submission.broker_id,
        name="Dover Branch",
    )
    retailer = office.db.scalars(select(Broker).where(Broker.id != submission.broker_id)).first()
    assert retailer
    office.db.add(other)
    office.db.commit()
    added = office.adds(
        submission, office.application(broker__office=other.name, broker__retailer=retailer.name)
    )
    office.adds(
        submission, office.application(broker__office="Deptford", broker__retailer="Elsewhere")
    )
    assert (submission.office_id, submission.retail_broker_id) == (other.id, retailer.id)
    office.deletes(added)
    assert (submission.office_id, submission.retail_broker_id) == (original, None)
    assert {"retailer_not_matched", "office_not_matched"} <= {
        n["code"] for n in office.page(submission)["attention"]
    }


@pytest.mark.parametrize(
    ("gone", "kept"),
    [("application", "schedule"), ("schedule", "application"), ("schedule", "schedule")],
)
def test_the_first_name_from_either_kind_of_paper_returns(
    office: Office, gone: str, kept: str
) -> None:
    def paper(kind: str, name: str) -> File:
        if kind == "application":
            return office.application(insured__legal_name=name)
        return office.table("named_insured_schedule", {"name": name, "relation": "first_named"})

    submission = office.opens()
    added = office.adds(submission, paper(gone, BIRCH))
    office.adds(submission, paper(kept, ALDER))
    assert _named(office, submission) == {BIRCH: False}
    office.deletes(added)
    assert office.page(submission)["insured"]["legal_name"] == ALDER
    assert _named(office, submission) == {ALDER: False}


@pytest.mark.parametrize("schedule", [True, False])
def test_a_corrected_header_does_not_acquire_a_conflicting_first_name(
    office: Office, schedule: bool
) -> None:
    submission = office.opens()
    added = office.adds(submission, office.application(insured__legal_name=BIRCH))
    paper = (
        office.table("named_insured_schedule", {"name": ALDER, "relation": "first_named"})
        if schedule
        else office.application(insured__legal_name=ALDER)
    )
    office.adds(submission, paper)
    office.corrects(submission, "legal_name", "Cedar Supply LLC")
    office.deletes(added)
    assert office.page(submission)["insured"]["legal_name"] == "Cedar Supply LLC"
    assert _named(office, submission) == {}


@pytest.mark.parametrize("kind", ["buildings", "states", "together"])
def test_only_the_last_difference_clears_a_decision_note(office: Office, kind: str) -> None:
    one = office.values({"building_value": 500}, {"building_number": 2, "building_value": 300})
    submission = office.opens(one)
    if kind == "buildings":
        reads = [("building", b.id, "sprinklered") for b in office.buildings(submission).values()]
        first = office.values({"sprinklered": "yes"})
        second = office.values({"building_number": 2, "sprinklered": "yes"})
    else:
        reads = [
            ("insured", submission.insured_id, "state"),
            ("location", submission.locations[0].id, "state"),
        ]
        first = office.application(insured__state="DE")
        second = office.values({"state": "OH"})
    decisions.record_basis(office.db, submission, DecisionKind.CLEARANCE, reads)
    office.db.commit()

    def count_notes() -> int:
        return sum(
            n["code"] == "decision_may_not_hold" and n["fields"] == [reads[0][2]]
            for n in office.page(submission)["attention"]
        )

    if kind == "together":
        both = office.adds(submission, first, second)
        assert count_notes() == 1
        office.deletes(both)
    else:
        a, b = office.adds(submission, first), office.adds(submission, second)
        assert count_notes() == 1
        office.deletes(a)
        assert count_notes() == 1
        office.deletes(b)
    assert count_notes() == 0


@pytest.mark.parametrize("support", ["document", "rule"])
def test_a_flag_still_supported_on_a_decided_file_keeps_its_words(
    office: Office, flagged: Flagged, support: str
) -> None:
    submission, added = flagged()
    db = office.db
    (flag,) = db.scalars(select(SpottedFlag).where(SpottedFlag.submission_id == submission.id))
    if support == "document":
        office.adds(submission, office.table("other", {"note": "An overloaded circuit"}))
        other = next(
            d
            for d in submission.documents
            if d.filename.startswith("other") and d.id != flag.document_id
        )
        db.add(
            SpottedFlag(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                version_id=flag.version_id,
                passage_id=flag.passage_id,
                document_id=other.id,
                page=1,
                quote="An overloaded circuit",
                evidence=Evidence.VERIFIED,
                statement="Circuit load",
                created_at=flag.created_at + timedelta(seconds=1),
                model="stand-in",
                prompt_version=flag.prompt_version,
                is_current=True,
                status=SpottedFlagStatus.RECORDED,
            )
        )
        db.flush()
        triage.rerun_kept(db, submission)
    score = current_score(db, submission)
    assert score is not None
    key = f"playbook:{flag.passage_id}"
    if support == "rule":
        # A rule and a document can use exactly the same words.
        from copy import deepcopy

        factors = deepcopy(score.factors)
        entry = next(f for f in factors["playbook_flags"] if f["key"] == key)
        entry["rules"] = [
            {
                "rule_id": str(uuid.uuid4()),
                "name": "Wiring",
                "message": "Old wiring",
                "subjects": [],
            }
        ]
        score.factors = factors
    submission.stage = Stage.READY_FOR_RATING
    reason = next(r["text"] for r in score.factors["reasons"] if r["link"] == key)
    assert "Old wiring" in reason
    office.deletes(added)
    triaged = office.page(submission, "/overview")["triage"]
    held = next(f for f in triaged["flags"]["passages"] if f["key"] == key)
    expected = "Circuit load" if support == "document" else "Old wiring"
    assert held["statement"] == expected
    assert "deleted" not in held["colour_words"]
    assert reason.replace("Old wiring", expected) in str(triaged["score"])


def test_a_reply_without_papers_leaves_agent_work_intact(
    office: Office, sign_in: SignIn, agent_replay: Callable[..., Any]
) -> None:
    from app.intake.erasure import drain
    from app.models import AgentFinding, OutsideDataResult
    from app.storage import get_store
    from test_agent_run import runs, start
    from uw_evals.agent_replay import replay_submission, skill_files

    db = office.db
    skill_files(db)
    runner = agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    reply = office.adds(submission)
    assert start(office.client, sign_in, submission).status_code == 202
    (run,) = runs(db, submission)
    key, session, web = run.record_key, run.remote_session_id, run.web_result_id
    assert key and session and web
    record = get_store().get(key)
    findings = select(AgentFinding.id).where(AgentFinding.run_id == run.id)
    before = set(db.scalars(findings))
    assert before
    office.deletes(reply)
    drain(db, submission.organisation_id)
    assert runner.forgotten == []
    assert runs(db, submission) == [run]
    assert (run.record_key, run.remote_session_id) == (key, session)
    assert get_store().get(key) == record
    assert db.get(OutsideDataResult, web) is not None
    assert set(db.scalars(findings)) == before


@pytest.mark.parametrize("replacement", [False, True])
def test_a_vehicle_group_needs_a_schedule_that_places_the_vehicle_in_it(
    office: Office, replacement: bool
) -> None:
    from app.models import VehicleGroup

    vin = "SYNTHTESTVEHICLE1"
    submission = office.opens(
        office.table("vehicle_schedule", {"vin": vin}), lines=("commercial_auto",)
    )
    groups = [
        VehicleGroup(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            vehicle_type=kind,
            count=1,
        )
        for kind in ("private_passenger", "public")
    ]
    office.db.add_all(groups)
    office.db.commit()

    def group() -> str | None:
        (vehicle,) = office.page(submission)["vehicles"]
        assert vehicle["vin"] == vin
        key: str | None = vehicle["vehicle_group_id"]
        return key

    def schedule(kind: str) -> File:
        return office.table("vehicle_schedule", {"vin": vin, "vehicle_type": kind})

    assert group() is None
    added = office.adds(submission, schedule("private_passenger"))
    assert group() == str(groups[0].id)
    if replacement:
        office.adds(submission, schedule("public"))
        assert group() == str(groups[0].id)
    office.deletes(added)
    assert group() == (str(groups[1].id) if replacement else None)


def test_a_note_that_quotes_a_deleted_document_goes_from_the_value_that_stays(
    office: Office,
) -> None:
    submission = office.opens(office.values({"building_value": 500_000}))
    added = office.adds(submission, office.values({"building_value": 700_000}))
    (note,) = office.fact(submission, "building_value").flags
    assert note.endswith("says 700000")
    office.deletes(added)
    fact = office.fact(submission, "building_value")
    assert (fact.value, fact.flags) == ("500000", [])


# -- what was asked for, and the time a loss run came onto the file ---------------------------

GL = "general_liability"


@pytest.fixture
def every_cell(monkeypatch: pytest.MonkeyPatch) -> None:
    """A loss run in a workbook gives claims alone. Read cell by cell it gives its periods too."""
    monkeypatch.setattr(loss_runs, "extract_spreadsheet", spreadsheet.extract_cells)


def _loss_run(office: Office, line: str | None, *, periods: bool = True) -> File:
    """The same claim, and the same five policy periods, with their line or without it."""
    named = {"line": line} if line else {}
    records: dict[str, dict[str, Any]] = {"claims[0]": {"claim_number": "A-1", "paid": 10} | named}
    for n, year in enumerate(range(2022, 2027) if periods else ()):
        days = {"period_start": f"{year}-02-01", "period_end": f"{year + 1}-02-01"}
        records[f"loss_periods[{n}]"] = days | named
    said = {f"{path}.{name}": v for path, record in records.items() for name, v in record.items()}
    cells = [{"field": p, "sheet": "Sheet", "cell": f"B{row}"} for row, p in enumerate(said, 1)]
    return office._file("loss_run", list(said.items()), {"cells": cells})


def _asks(office: Office, submission: Submission) -> None:
    """The broker is asked for what is missing. All rows of one test have the same time, so the
    question is set back an hour, and what was there before it two."""
    office.db.expire_all()
    ask.ask(office.db, submission, ask.missing(office.db, submission))
    for model in (AskItem, Document, Fact, Loss, LossPeriod):
        back = timedelta(hours=1 if model is AskItem else 2)
        times = {name: getattr(model, name) - back for name in ("created_at", "updated_at")}
        office.db.execute(update(model).values(times).execution_options(synchronize_session=False))


def _closed(office: Office, submission: Submission) -> dict[str, ReceivedBy | None]:
    office.db.expire_all()
    return {item.label: item.received_by for item in ask.tick_off(office.db, submission)}


@pytest.mark.parametrize("periods", [True, False])
def test_the_same_claims_by_line_were_received(
    office: Office, every_cell: None, periods: bool
) -> None:
    submission = office.opens(_loss_run(office, None), lines=(GL,))
    _asks(office, submission)
    office.adds(submission, _loss_run(office, GL, periods=periods))
    closed = _closed(office, submission)
    # The loss run and, with its periods, the run by line and each of the five years.
    assert len(closed) == (7 if periods else 1)
    assert set(closed.values()) == {ReceivedBy.EMAIL}


def test_a_loss_run_tied_to_the_file_after_the_question_was_received(
    office: Office, every_cell: None
) -> None:
    submission = office.opens(_loss_run(office, None), lines=(GL,))
    unsorted = office._arrives(
        "follow_up", [], [_loss_run(office, GL, periods=False)], uncertain=True
    )
    _asks(office, submission)
    office.sort(unsorted, kind="follow_up", submission_id=str(submission.id))
    assert list(_closed(office, submission).values()) == [ReceivedBy.EMAIL]


def test_what_a_deletion_writes_again_was_not_received(office: Office, every_cell: None) -> None:
    submission = office.opens(lines=(GL, "commercial_auto"))
    added = office.adds(submission, _loss_run(office, None))
    office.adds(submission, _loss_run(office, GL))
    _asks(office, submission)
    office.deletes(added)
    assert list(_closed(office, submission).values()) == [None]
