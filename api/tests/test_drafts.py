"""The prepared ask and drafts to copy: what is missing is asked, ticked off
as it arrives, and drafted for a person to copy. Nothing is ever sent."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from app import facts, llm
from app.enums import (
    AskItemKind,
    DraftTemplate,
    EmailSource,
    FactSource,
    FactStatus,
    ReceivedBy,
    RoleKey,
    Stage,
    WrittenBy,
)
from app.main import app as fastapi_app
from app.models import (
    AskItem,
    Broker,
    Document,
    Draft,
    Fact,
    InboundEmail,
    Insured,
    Organisation,
    Submission,
    User,
)
from app.risk import ask, drafts
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session
from test_after_a_deletion import GL, File, Office, _asks, every_cell, office  # noqa: F401

EFFECTIVE = date(2027, 1, 1)
STATE = "requested_coverage.general_liability.governing_state"


def _submission(db: Session) -> Submission:
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    insured = Insured(
        organisation_id=broker.organisation_id,
        legal_name=f"Drafts test {uuid.uuid4().hex[:6]} LLC",
        sic_code="1711",
        state="TX",
    )
    db.add(insured)
    db.flush()
    s = Submission(
        organisation_id=broker.organisation_id,
        reference=f"T-{uuid.uuid4().hex[:8]}",
        insured_id=insured.id,
        broker_id=broker.id,
        lines=["general_liability"],
        effective_date=EFFECTIVE,
        stage=Stage.IN_REVIEW,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
    )
    db.add(s)
    db.flush()
    db.refresh(s)
    return s


@pytest.fixture
def underwriter(person: Callable[[RoleKey], User]) -> User:
    return person(RoleKey.UNDERWRITER)


def _state_item(db: Session, s: Submission) -> AskItem:
    return next(i for i in ask.all_items(db, s) if i.field == STATE)


def test_a_draft_writes_the_ask_and_names_only_open_items(db: Session, underwriter: User) -> None:
    s = _submission(db)
    draft = drafts.write(db, s, DraftTemplate.MISSING_INFORMATION, underwriter)
    items = ask.open_items(db, s)
    labels = {i.label for i in items}
    assert "General liability: governing state" in labels
    assert any(i.kind == AskItemKind.DOCUMENT for i in items)
    assert any(i.kind == AskItemKind.NAMED_INSUREDS for i in items)
    assert all(label in draft.body for label in labels)
    assert draft.written_by == WrittenBy.CODE and draft.copied_at is None
    # Writing again asks for nothing twice.
    drafts.write(db, s, DraftTemplate.MISSING_INFORMATION, underwriter)
    assert len(ask.open_items(db, s)) == len(items)

    # A person gives the governing state: the item is ticked off, by a person.
    facts.enter_value(db, s, "coverage.general_liability.governing_state", "TX", underwriter)
    db.flush()
    db.expire(s)
    ask.tick_off(db, s)
    item = _state_item(db, s)
    assert item.received_on is not None and item.received_by == ReceivedBy.PERSON
    follow = drafts.write(db, s, DraftTemplate.FOLLOW_UP, underwriter)
    assert "governing state" not in follow.body
    assert str(item.id) not in follow.items


def test_an_item_is_ticked_off_by_a_follow_up_email_that_brings_it(
    db: Session, underwriter: User
) -> None:
    s = _submission(db)
    drafts.write(db, s, DraftTemplate.MISSING_INFORMATION, underwriter)
    email = InboundEmail(
        organisation_id=s.organisation_id,
        source=EmailSource.UPLOAD,
        sender="broker@aldergate.example",
        subject="RE: what you asked for",
        body="The governing state is Texas.",
        received_at=datetime.now(UTC),
        storage_key=f"emails/{uuid.uuid4().hex}.eml",
        size_bytes=1,
        sha256=uuid.uuid4().hex * 2,
    )
    db.add(email)
    db.flush()
    document = Document(
        organisation_id=s.organisation_id,
        submission_id=s.id,
        inbound_email_id=email.id,
        filename="application.pdf",
        content_type="application/pdf",
        storage_key=f"docs/{uuid.uuid4().hex}.pdf",
        size_bytes=1,
        sha256=uuid.uuid4().hex * 2,
    )
    db.add(document)
    db.flush()
    # What the reader does with the email's document: the value, and its fact.
    s.requested_coverage = {"general_liability": {"governing_state": "TX"}}
    db.add(
        Fact(
            organisation_id=s.organisation_id,
            submission_id=s.id,
            subject_type="submission",
            subject_id=s.id,
            field=STATE,
            value="TX",
            source_type=FactSource.DOCUMENT,
            document_id=document.id,
            page=1,
            quote="Texas",
            provider="builtin",
            provider_version="test",
            evidence="verified",
            confidence=Decimal(1),
            status=FactStatus.PROPOSED,
            flags=[],
        )
    )
    db.flush()
    db.expire(s)
    done = ask.tick_off(db, s)
    assert [i.field for i in done if i.field == STATE] == [STATE]
    assert _state_item(db, s).received_by == ReceivedBy.EMAIL


def test_a_person_ticks_an_item_off_by_hand(db: Session, underwriter: User) -> None:
    s = _submission(db)
    drafts.write(db, s, DraftTemplate.MISSING_NAMED_INSUREDS, underwriter)
    items = ask.open_items(db, s)
    assert [i.kind for i in items] == [AskItemKind.NAMED_INSUREDS]
    ask.mark_received(db, s, items[0], underwriter)
    assert ask.open_items(db, s) == []
    with pytest.raises(drafts.Refused, match="still open"):
        drafts.write(db, s, DraftTemplate.FOLLOW_UP, underwriter)


def test_a_decline_draft_states_only_the_logged_reason(db: Session, underwriter: User) -> None:
    s = _submission(db)
    with pytest.raises(drafts.Refused, match="reason"):
        drafts.write(db, s, DraftTemplate.DECLINE, underwriter, reason="  ")
    reason = "Roofing work is outside our appetite for this class."
    draft = drafts.write(db, s, DraftTemplate.DECLINE, underwriter, reason=reason)
    assert reason in draft.body
    assert draft.items == []  # it asks for nothing
    # Nothing of the workbench's own: no score, tier, rule or figure.
    for word in ("score", "tier", "Adverse", "Caution", "rule", "$"):
        assert word not in draft.body


def test_nothing_has_a_sent_time_and_nothing_sends(db: Session, underwriter: User) -> None:
    columns = {c.key for c in inspect(Draft).columns}
    assert not {c for c in columns if "sent" in c}
    assert "copied_at" in columns
    paths = [getattr(r, "path", "") for r in fastapi_app.routes]
    assert not [p for p in paths if "send" in p.lower()]
    s = _submission(db)
    draft = drafts.write(db, s, DraftTemplate.MISSING_LOSS_RUNS, underwriter)
    assert all(
        i.kind in (AskItemKind.LOSS_RUN_YEAR, AskItemKind.DOCUMENT) for i in ask.open_items(db, s)
    )
    drafts.copy(db, s, draft, underwriter)
    assert draft.copied_at is not None


def test_a_model_worded_follow_up_keeps_the_codes_list_and_drops_a_figure(
    db: Session, underwriter: User
) -> None:
    class Stand(llm.NoModelClient):
        def structured(self, **_: object) -> llm.Reply:
            return llm.Reply(
                data={
                    "opening": "Following up on our request about the insured.",
                    "closing": "We can quote by 5 December at $40,000.",
                },
                model="stand-in",
                usage={},
            )

    s = _submission(db)
    drafts.write(db, s, DraftTemplate.MISSING_INFORMATION, underwriter)
    follow = drafts.write(
        db, s, DraftTemplate.FOLLOW_UP, underwriter, worded_by_model=True, client=Stand("stand-in")
    )
    assert follow.written_by == WrittenBy.MODEL and follow.prompt_version == drafts.PROMPT_VERSION
    assert "Following up on our request about the insured." in follow.body
    assert "$40,000" not in follow.body  # the closing stated a figure: the code's own is used
    assert "General liability: governing state" in follow.body


def test_the_tick_prepares_a_follow_up_once_an_ask_is_older_than_the_days(
    db: Session, underwriter: User
) -> None:
    """The tick no longer writes a `draft` of template follow-up (depth contract 15): it
    prepares one `follow_up` for the underwriter and the file's contact, by code, once."""
    from app.followups import job as follow_ups
    from app.models import FollowUp, FollowUpFile

    s = _submission(db)
    s.assigned_underwriter_id = underwriter.id
    drafts.write(db, s, DraftTemplate.MISSING_INFORMATION, underwriter)
    organisation = db.get(Organisation, s.organisation_id)
    assert organisation is not None
    today = date(2026, 11, 23)  # a Monday

    def prepared() -> list[FollowUp]:
        return list(
            db.scalars(
                select(FollowUp)
                .join(FollowUpFile, FollowUpFile.follow_up_id == FollowUp.id)
                .where(FollowUpFile.submission_id == s.id)
            )
        )

    for item in ask.open_items(db, s):
        item.asked_on = today - timedelta(days=3)
    db.flush()
    follow_ups.follow_up_job(db, organisation, today)
    assert prepared() == []  # not yet
    for item in ask.open_items(db, s):
        item.asked_on = today - timedelta(days=8)
    db.flush()
    first = follow_ups.follow_up_job(db, organisation, today)
    assert first["written"] >= 1
    (made,) = prepared()
    assert made.user_id == underwriter.id and made.copied_at is None
    assert s.reference in made.body  # written by code; unattended work asks no model
    # The tick writes no follow-up draft any more.
    assert [d for d in drafts.drafts_of(db, s) if d.template == DraftTemplate.FOLLOW_UP] == []
    # Safe to run again: no second follow-up for the same ask.
    follow_ups.follow_up_job(db, organisation, today)
    assert [f.id for f in prepared()] == [made.id]


def test_the_routes_write_and_copy_a_draft(
    client: TestClient, db: Session, sign_in: Callable[[str], dict[str, str]]
) -> None:
    s = _submission(db)
    headers = sign_in("priya")
    base = f"/api/submissions/{s.id}"
    written = client.post(
        f"{base}/drafts", headers=headers, json={"template": "missing_information"}
    )
    assert written.status_code == 201, written.text
    draft = written.json()["drafts"][0]
    assert draft["copied_at"] is None
    copied = client.post(f"{base}/drafts/{draft['id']}/copy", headers=headers)
    assert copied.json()["drafts"][0]["copied_at"] is not None
    asked = client.get(f"{base}/ask", headers=headers).json()
    assert asked["items"] and all(m["asked_on"] for m in asked["missing"])
    indication = client.post(f"{base}/drafts", headers=headers, json={"template": "indication"})
    assert indication.status_code == 422  # the hand-off lane's


@pytest.mark.parametrize(
    "sentence",
    [
        "We look forward to offering terms at a very competitive price.",
        "Kindly reply by next Friday.",
        "It comes to one hundred thousand in all.",
        "Ms Jane Doe will call you.",
        "The cost is €500.",
    ],
)
def test_a_model_sentence_that_is_not_courtesy_is_dropped(sentence: str) -> None:
    assert drafts._kept(sentence, "Drafts Test LLC") is None


def test_a_courteous_sentence_about_the_insured_is_kept() -> None:
    text = "Following up on our request about Drafts Test LLC."
    assert drafts._kept(text, "Drafts Test LLC") == text


def test_ticking_off_twice_logs_once_and_no_evidence_is_not_received(
    db: Session, underwriter: User
) -> None:
    s = _submission(db)
    drafts.write(db, s, DraftTemplate.MISSING_INFORMATION, underwriter)
    item = _state_item(db, s)
    ask.mark_received(db, s, item, underwriter)
    ask.mark_received(db, s, item, underwriter)
    from app.models import ActivityEvent

    logged = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.subject_id == item.id, ActivityEvent.action == "ask.item_received"
        )
    ).all()
    assert len(logged) == 1
    # An item that drops out of what is missing with nothing behind it is not "received".
    s.lines = ["workers_compensation"]  # the governing state of general liability is moot
    db.flush()
    db.expire(s)
    named = next(i for i in ask.open_items(db, s) if i.kind == AskItemKind.DOCUMENT)
    named.field = "something_no_longer_asked"
    db.flush()
    closed = ask.tick_off(db, s)
    assert named in closed and named.received_by is None


def _periods(desk: Office, *years: int, line: str = GL, first_month: int = 2) -> File:
    said = {}
    for n, year in enumerate(years):
        month = first_month if n == 0 else 2
        said[f"loss_periods[{n}].line"] = line
        said[f"loss_periods[{n}].period_start"] = f"{year}-{month:02}-01"
        said[f"loss_periods[{n}].period_end"] = f"{year + 1}-02-01"
    cells = [{"field": p, "sheet": "Sheet", "cell": f"B{row}"} for row, p in enumerate(said, 1)]
    return desk._file("loss_run", list(said.items()), {"cells": cells})


def _asked(desk: Office, s: Submission, about: str) -> AskItem:
    _asks(desk, s)
    (item,) = [i for i in ask.open_items(desk.db, s) if about in i.label]
    return item


def _closed(desk: Office, s: Submission, item: AskItem) -> str | None:
    desk.db.flush()
    desk.db.expire_all()
    assert item in ask.tick_off(desk.db, s)
    (shown,) = [i for i in desk.page(s, "/ask")["items"] if i["id"] == str(item.id)]
    assert shown["received_on"]
    return shown["received_by"]  # type: ignore[no-any-return]


@pytest.fixture
def desk(office: Office, every_cell: None) -> Office:  # noqa: F811
    return office


@pytest.mark.parametrize("change", ["date", "drop"])
def test_a_year_that_is_no_longer_asked_about_was_not_received(
    desk: Office,
    change: str,
) -> None:
    s = desk.opens(_periods(desk, 2023, 2024, 2025, 2026), lines=(GL,))
    item = _asked(desk, s, "2022")
    desk.adds(s, _periods(desk, 2022, line="commercial_auto"))
    if change == "drop":
        s.dropped_lines = [{"line": GL, "reason": "No longer wanted"}]
    else:
        desk.corrects(s, "effective_date", "2028-02-01")
    assert _closed(desk, s, item) is None
    assert f"No longer missing, but not received: {item.label}" in [
        e["summary"] for e in desk.log(s)
    ]


def test_the_days_of_the_years_move_over_an_old_loss_run(desk: Office) -> None:
    s = desk.opens(_periods(desk, 2022, 2023, 2024, 2025, 2026, first_month=6), lines=(GL,))
    item = _asked(desk, s, "2022")
    desk.adds(s, _periods(desk, 2027))
    desk.corrects(s, "effective_date", "2027-06-01")
    assert _closed(desk, s, item) is None


@pytest.mark.parametrize("year", [2022, 2026])
def test_a_year_that_came_was_received(desk: Office, year: int) -> None:
    other_years = [y for y in range(2022, 2027) if y != year]
    s = desk.opens(_periods(desk, *other_years), lines=(GL,))
    item = _asked(desk, s, str(year))
    desk.adds(s, _periods(desk, year))
    assert _closed(desk, s, item) == "email"
    assert f"Received what was asked for: {item.label}" in [e["summary"] for e in desk.log(s)]


@pytest.mark.parametrize("came", [True, False])
def test_a_statement_of_values_is_received_only_when_there_is_one(
    desk: Office,
    came: bool,
) -> None:
    s = desk.opens(_periods(desk, 2026), lines=(GL, "property"))
    item = _asked(desk, s, "statement of values")
    desk.adds(s, _periods(desk, 2025))
    if came:
        desk.adds(s, desk.values({"building_value": 450000}))
    else:
        s.dropped_lines = [{"line": "property", "reason": "No longer wanted"}]
    assert _closed(desk, s, item) == ("email" if came else None)


@pytest.mark.parametrize("line", [GL, "commercial_auto"])
def test_a_loss_run_is_received_for_its_own_line(
    desk: Office,
    line: str,
) -> None:
    s = desk.opens(lines=(GL, "commercial_auto"))
    item = _asked(desk, s, "Commercial auto: loss run")
    desk.adds(s, _periods(desk, 2026, line=line))
    if line == GL:
        s.dropped_lines = [{"line": "commercial_auto", "reason": "No longer wanted"}]
    assert _closed(desk, s, item) == (None if line == GL else "email")


@pytest.mark.parametrize("came", [True, False])
def test_a_loss_run_by_line_is_received_when_one_came(
    desk: Office,
    came: bool,
) -> None:
    s = desk.opens(_periods(desk, 2026), lines=(GL,))
    incomplete = desk.adds(s, _periods(desk, 2023, line=""))
    item = _asked(desk, s, "by line")
    if came:
        desk.adds(s, _periods(desk, 2025))
    desk.deletes(incomplete)
    assert _closed(desk, s, item) == ("email" if came else None)


def test_a_value_of_another_record_is_not_the_one_asked_for(desk: Office) -> None:
    s = desk.opens(_periods(desk, 2026), lines=(GL,))
    field = ask.Missing(AskItemKind.FIELD, "Policy period from", "period_start", None)
    (item,) = ask.ask(desk.db, s, [field])
    _asks(desk, s)
    desk.adds(s, desk.values({"building_value": 123000}))
    assert _closed(desk, s, item) is None


@pytest.mark.parametrize("change", ["dropped", "removed"])
def test_a_paper_for_a_line_no_longer_requested_does_not_count(desk: Office, change: str) -> None:
    s = desk.opens(lines=(GL, "property"))
    item = _asked(desk, s, "statement of values")
    desk.adds(s, desk.values({"building_value": 150000}))
    if change == "dropped":
        s.dropped_lines = [{"line": "property", "reason": "No longer wanted"}]
    else:
        desk.corrects(s, "lines", [GL])
    assert _closed(desk, s, item) is None


def test_a_new_period_must_cover_the_right_line_and_year(desk: Office) -> None:
    s = desk.opens(_periods(desk, 2022, line="commercial_auto"), lines=(GL,))
    item = _asked(desk, s, "2022")
    desk.corrects(s, "line", GL)
    desk.adds(s, _periods(desk, 2021, 2023), _periods(desk, 2022, line="property"))
    assert _closed(desk, s, item) is None


def test_a_claim_added_by_hand_is_no_loss_run(desk: Office) -> None:
    s = desk.opens(lines=(GL,))
    incomplete = desk.adds(s, _periods(desk, 2023, line=""))
    item = _asked(desk, s, "by line")
    entered = desk.client.post(
        f"/api/submissions/{s.id}/claims",
        headers=desk.headers,
        json={"claim_number": "4471-B", "line": GL},
    )
    assert entered.status_code == 200, entered.text
    desk.deletes(incomplete)
    assert _closed(desk, s, item) is None


def test_correcting_the_line_of_an_old_period_does_not_bring_a_loss_run(desk: Office) -> None:
    s = desk.opens(_periods(desk, 2022, line="commercial_auto"), lines=(GL,))
    item = _asked(desk, s, "General liability: loss run")
    desk.corrects(s, "line", GL)
    assert _closed(desk, s, item) is None


def test_a_loss_run_cannot_answer_a_request_for_an_application(desk: Office) -> None:
    s = desk.opens(lines=(GL,))
    item = _asked(desk, s, "Application, for every line")
    desk.adds(s, _periods(desk, 2026))
    s.dropped_lines = [{"line": GL, "reason": "No longer wanted"}]
    assert _closed(desk, s, item) is None
