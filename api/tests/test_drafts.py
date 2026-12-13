"""The prepared ask and drafts to copy: what is missing is asked, ticked off
as it arrives, and drafted for a person to copy. Nothing is ever sent."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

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
from app.followups.steps import file_steps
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
    TickSettings,
    User,
)
from app.risk import ask, drafts
from app.risk.shapes import ask_out
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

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


def test_dropping_a_line_stops_new_and_outstanding_requests_until_restored(
    db: Session, underwriter: User
) -> None:
    s = _submission(db)
    s.lines = ["general_liability", "commercial_auto"]
    drafts.write(db, s, DraftTemplate.MISSING_INFORMATION, underwriter)
    auto = {i.id for i in ask.open_items(db, s) if i.line == "commercial_auto"}
    assert auto
    s.dropped_lines = [{"line": "commercial_auto"}]
    visible = ask_out(db, s)
    assert all(i.line != "commercial_auto" for i in visible.missing)
    assert not auto.intersection(i.id for i in visible.items)
    settings = TickSettings(follow_up_days=1, follow_up_limit=2)
    steps = file_steps(db, [s], EFFECTIVE, settings, ZoneInfo("UTC"))
    assert steps[s.id].items and all(i.item.id not in auto for i in steps[s.id].items)
    follow = drafts.write(db, s, DraftTemplate.FOLLOW_UP, underwriter)
    assert not auto.intersection(uuid.UUID(i) for i in follow.items)
    s.dropped_lines = []
    assert {i.id for i in ask.open_items(db, s) if i.line == "commercial_auto"} == auto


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
