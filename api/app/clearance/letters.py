"""Broker of record letters (whole-path 10.3, B1): the only way to displace the cleared or
incumbent broker.

A person records a letter from a document on the file (`record_letter`), confirming that
it is on the insured's letterhead and signed, by whom and in what title; a letter
missing either is recorded as rejected, with the reason. A pending letter takes effect
on `effective_on`, the day it was received plus the settings' rescission business days
(`effective_on`, the one function that works it out); the daily job
(`make_effective`) makes it so. Until then the existing broker may bring a rescinding
letter (`record_rescission`), and a person may reject it with a reason
(`reject_letter`).

On a competing broker flag, a choice that displaces the incumbent's broker, or the broker
whose clearance holds the insured, is offered only with an effective letter appointing
the broker that would proceed, for every line in common (`waits_for`). The letter's
lines limit what it displaces. Nothing here sends anything.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, clock
from app.clearance import business_days, window, wording
from app.clearance import settings as clearance_settings
from app.enums import (
    ActorType,
    ClearanceKind,
    ClearanceResolution,
    DocumentType,
    LetterStatus,
    Line,
)
from app.models import (
    Broker,
    BrokerOfRecordLetter,
    ClearanceFinding,
    Document,
    Insured,
    Organisation,
    Submission,
    User,
)
from app.workflow.core import ENDED_STAGES

ACTOR = "clearance"
EFFECTIVE = "clearance.letter_effective"


class Refused(ValueError):
    """Why the letter cannot be recorded or changed, in words for the person."""


def effective_on(db: Session, organisation_id: uuid.UUID, received_on: date) -> date:
    """The day a letter received on `received_on` takes effect: the settings' rescission
    business days later (Monday to Friday, no holiday calendar)."""
    days = clearance_settings.current(db, organisation_id).rescission_business_days
    return business_days.add(received_on, days)


def _lines(lines: list[str]) -> str:
    return wording.lines_words(lines).lower()


def _log(
    db: Session,
    submission: Submission,
    letter: BrokerOfRecordLetter,
    action: str,
    summary: str,
    user: User | None,
    details: dict[str, Any] | None = None,
) -> None:
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=action,
        subject_type="broker_of_record_letter",
        subject_id=letter.id,
        submission_id=submission.id,
        summary=summary,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else ACTOR,
        details={"letter_id": str(letter.id), **(details or {})},
    )


def _group(db: Session, insured: Insured) -> list[uuid.UUID]:
    """Every insured record known to be the same insured."""
    from app.clearance import engine

    root = engine.root_id(insured)
    return list(
        db.scalars(
            select(Insured.id).where(
                Insured.organisation_id == insured.organisation_id,
                (Insured.id == root) | (Insured.same_as_insured_id == root),
            )
        )
    )


def letters_for(db: Session, submission: Submission) -> list[BrokerOfRecordLetter]:
    """The letters about the submission's insured, on any of its files, newest first."""
    return list(
        db.scalars(
            select(BrokerOfRecordLetter)
            .where(
                BrokerOfRecordLetter.organisation_id == submission.organisation_id,
                BrokerOfRecordLetter.insured_id.in_(_group(db, submission.insured)),
            )
            .order_by(BrokerOfRecordLetter.received_at.desc(), BrokerOfRecordLetter.id)
        )
    )


def documents(db: Session, submission: Submission) -> list[Document]:
    """Documents on the file a letter may be recorded from: those typed as a broker of
    record letter that no letter has been recorded from yet."""
    used = select(BrokerOfRecordLetter.document_id).where(
        BrokerOfRecordLetter.organisation_id == submission.organisation_id,
        BrokerOfRecordLetter.document_id.is_not(None),
    )
    return list(
        db.scalars(
            select(Document)
            .where(
                Document.organisation_id == submission.organisation_id,
                Document.submission_id == submission.id,
                Document.type == DocumentType.BROKER_OF_RECORD_LETTER,
                Document.id.not_in(used),
            )
            .order_by(Document.created_at, Document.id)
        )
    )


def file_documents(db: Session, submission: Submission) -> list[Document]:
    """Every document on the files of the insured, as a rescinding letter may be any of
    them: the existing broker sends it on its own file, as often as not."""
    from app.clearance import engine

    files = [submission.id, *(s.id for s in engine.same_insured_all(db, submission))]
    return list(
        db.scalars(
            select(Document)
            .where(
                Document.organisation_id == submission.organisation_id,
                Document.submission_id.in_(files),
            )
            .order_by(Document.created_at, Document.id)
        )
    )


def pending_here(db: Session, submission: Submission) -> list[BrokerOfRecordLetter]:
    return [
        letter
        for letter in letters_for(db, submission)
        if letter.status == LetterStatus.PENDING and letter.submission_id == submission.id
    ]


def _received_at(db: Session, organisation_id: uuid.UUID, day: date) -> datetime:
    return datetime.combine(day, time(12, 0), tzinfo=clock.zone(db, organisation_id)).astimezone(
        UTC
    )


def record_letter(
    db: Session,
    submission: Submission,
    user: User,
    *,
    document: Document,
    on_letterhead: bool,
    signed: bool,
    signed_by: str | None,
    signer_title: str | None,
    letter_date: date | None,
    received_on: date | None,
    lines: list[Line],
    from_broker: Broker | None,
    received_at: datetime | None = None,
    today: date | None = None,
) -> BrokerOfRecordLetter:
    """Record a letter from a document on the file, as the person confirms it. Raises
    `Refused`. A letter not on letterhead, or not signed, is recorded as rejected.
    `today` is the day it is recorded on (the organisation's, unless the seed says)."""
    from app.clearance import engine

    today = today or clock.today(db, submission.organisation_id)

    if document.submission_id != submission.id or document.organisation_id != (
        submission.organisation_id
    ):
        raise Refused("The letter must be a document on this file")
    if document not in documents(db, submission):
        raise Refused(
            "A letter has already been recorded from that document, or it is not"
            " typed as a broker of record letter"
        )
    lines = [Line(x) for x in dict.fromkeys(lines)]
    if not lines:
        raise Refused("Name the lines the letter covers")
    signed_by = (signed_by or "").strip() or None
    signer_title = (signer_title or "").strip() or None
    if signed and not signed_by:
        raise Refused("Name who signed it")
    from app.clearance import wholesale

    if not wholesale.retailer_known(submission):
        raise Refused(
            "The retailer behind this wholesaler's submission is not known: name it first,"
            " so the letter appoints the right broker"
        )
    to_broker = engine.retailer_id(submission)
    if from_broker is not None and from_broker.id == to_broker:
        raise Refused("The letter appoints this file's broker: name the broker it replaces")
    if received_at is None:
        # When it arrived: the document's arrival, unless the person says another day.
        zone = clock.zone(db, submission.organisation_id)
        arrived = document.created_at
        if received_on is None or (
            arrived is not None and arrived.astimezone(zone).date() == received_on
        ):
            received_at = arrived or _received_at(
                db,
                submission.organisation_id,
                received_on or today,
            )
        else:
            received_at = _received_at(db, submission.organisation_id, received_on)
    received_day = received_at.astimezone(clock.zone(db, submission.organisation_id)).date()
    if received_day > today:
        raise Refused("The letter cannot have been received after today")
    # The rescission window runs from the day it arrived: never before the document came,
    # nor before the letter was written.
    zone = clock.zone(db, submission.organisation_id)
    if (
        document.created_at is not None
        and received_day < document.created_at.astimezone(zone).date()
    ):
        raise Refused("The letter cannot have been received before its document arrived")
    if letter_date is not None and letter_date > received_day:
        raise Refused("The letter cannot be dated after the day it was received")
    missing = [
        w for w, ok in (("not on letterhead", on_letterhead), ("not signed", signed)) if not ok
    ]
    letter = BrokerOfRecordLetter(
        organisation_id=submission.organisation_id,
        insured_id=submission.insured_id,
        submission_id=submission.id,
        from_broker_id=from_broker.id if from_broker else None,
        to_broker_id=to_broker,
        lines=[x.value for x in lines],
        document_id=document.id,
        on_letterhead=on_letterhead,
        signed_by=signed_by if signed else None,
        signer_title=signer_title,
        letter_date=letter_date,
        received_at=received_at,
        effective_on=effective_on(db, submission.organisation_id, received_day),
        status=LetterStatus.REJECTED if missing else LetterStatus.PENDING,
        status_reason=("Rejected: " + " and ".join(missing)) if missing else None,
        recorded_by_user_id=user.id,
    )
    db.add(letter)
    db.flush()
    appoints = db.get_one(Broker, to_broker).name
    replaces = f" in place of {from_broker.name}" if from_broker else ""
    if missing:
        summary = (
            f"Broker of record letter recorded and rejected ({' and '.join(missing)}):"
            f" it would have appointed {appoints} for {_lines(letter.lines)}{replaces}"
        )
    else:
        summary = (
            f"Broker of record letter recorded: {appoints} for {_lines(letter.lines)}{replaces},"
            f" signed by {signed_by}{', ' + signer_title if signer_title else ''}. It takes"
            f" effect on {wording.date_words(letter.effective_on)} unless rescinded"
        )
    _log(
        db,
        submission,
        letter,
        "clearance.letter_recorded",
        summary,
        user,
        {"status": letter.status.value, "effective_on": letter.effective_on.isoformat()},
    )
    # Recorded after its rescission days have passed: it takes effect now, as the daily
    # job would have made it.
    if letter.status == LetterStatus.PENDING and letter.effective_on <= today:
        letter.status = LetterStatus.EFFECTIVE
        db.flush()
        _log(
            db,
            submission,
            letter,
            EFFECTIVE,
            f"Broker of record letter effective: {appoints} for {_lines(letter.lines)}",
            None,
            {"as_of": today.isoformat()},
        )
    return letter


def _pending(letter: BrokerOfRecordLetter) -> None:
    if letter.status != LetterStatus.PENDING:
        raise Refused(f"The letter is {letter.status.value}, not pending")


def reject_letter(
    db: Session, submission: Submission, letter: BrokerOfRecordLetter, reason: str, user: User
) -> None:
    """A person rejects a pending letter, with the reason. Raises `Refused`."""
    reason = reason.strip()
    if not reason:
        raise Refused("A reason is required")
    _pending(letter)
    letter.status = LetterStatus.REJECTED
    letter.status_reason = reason
    db.flush()
    _log(
        db,
        submission,
        letter,
        "clearance.letter_rejected",
        f"Broker of record letter rejected: {reason}",
        user,
        {"reason": reason},
    )


def record_rescission(
    db: Session,
    submission: Submission,
    letter: BrokerOfRecordLetter,
    document: Document,
    received_on: date,
    user: User,
) -> None:
    """The existing broker's rescinding letter, received before the letter took effect,
    rescinds it. Raises `Refused`."""
    _pending(letter)
    if document.organisation_id != submission.organisation_id or document not in file_documents(
        db, submission
    ):
        raise Refused("The rescinding letter must be a document on a file of this insured")
    if document.id == letter.document_id:
        raise Refused("That is the letter itself")
    if received_on > clock.today(db, submission.organisation_id):
        raise Refused("The rescinding letter cannot have been received after today")
    zone = clock.zone(db, submission.organisation_id)
    if received_on < letter.received_at.astimezone(zone).date():
        raise Refused("The rescinding letter cannot have been received before the letter")
    if (
        document.created_at is not None
        and received_on < document.created_at.astimezone(zone).date()
    ):
        raise Refused("The rescinding letter cannot have been received before its document arrived")
    if received_on >= letter.effective_on:
        raise Refused(
            f"Too late: the letter took effect on {wording.date_words(letter.effective_on)}"
        )
    letter.status = LetterStatus.RESCINDED
    letter.rescinding_document_id = document.id
    letter.status_reason = f"Rescinded by a letter received on {wording.date_words(received_on)}"
    db.flush()
    _log(
        db,
        submission,
        letter,
        "clearance.letter_rescinded",
        f"Broker of record letter rescinded by {document.filename}, received"
        f" {wording.date_words(received_on)}",
        user,
        {"rescinding_document_id": str(document.id), "received_on": received_on.isoformat()},
    )


def make_effective(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """The tick's job: a pending letter whose rescission days have passed takes effect.
    Safe to run again."""
    made = 0
    for letter in db.scalars(
        select(BrokerOfRecordLetter)
        .where(
            BrokerOfRecordLetter.organisation_id == organisation.id,
            BrokerOfRecordLetter.status == LetterStatus.PENDING,
            BrokerOfRecordLetter.effective_on <= as_of,
        )
        .order_by(BrokerOfRecordLetter.effective_on, BrokerOfRecordLetter.id)
        # A person rescinding or rejecting it at this moment goes first.
        .with_for_update(skip_locked=True)
    ).all():
        on = db.get(Submission, letter.submission_id) if letter.submission_id else None
        if on is not None and on.stage in ENDED_STAGES:
            continue  # its file has ended: nothing for it to let proceed
        letter.status = LetterStatus.EFFECTIVE
        db.flush()
        made += 1
        submission = db.get(Submission, letter.submission_id) if letter.submission_id else None
        if submission is not None:
            appoints = db.get_one(Broker, letter.to_broker_id).name
            _log(
                db,
                submission,
                letter,
                EFFECTIVE,
                f"Broker of record letter effective: {appoints} for {_lines(letter.lines)}",
                None,
                {"as_of": as_of.isoformat()},
            )
    return {"effective": made}


# -- what a letter lets proceed ----------------------------------------------------------


def _displaced(
    finding: ClearanceFinding, resolution: ClearanceResolution
) -> tuple[str, str] | None:
    """For a choice on a competing broker flag that lets one side proceed: (the side that
    proceeds, the side displaced), as "this" and "other"."""
    if finding.kind != ClearanceKind.COMPETING_BROKER:
        return None
    if resolution == ClearanceResolution.THIS_ONE_PROCEEDS:
        return "this", "other"
    if resolution == ClearanceResolution.THE_OTHER_PROCEEDS:
        return "other", "this"
    return None


def waits_for(
    db: Session,
    submission: Submission,
    finding: ClearanceFinding,
    resolution: ClearanceResolution,
    other: Submission | None,
    today: date,
) -> str | None:
    """Why this choice waits for a broker of record letter, or None if it may be made.
    It waits when it displaces the incumbent's broker, or the broker whose clearance
    holds the insured, and no effective letter appoints the broker that would proceed for
    every line the flag is about."""
    from app.clearance import engine

    sides = _displaced(finding, resolution)
    if sides is None or other is None:
        return None
    proceeds_side, displaced_side = sides
    proceeds = submission if proceeds_side == "this" else other
    displaced = other if proceeds_side == "this" else submission
    incumbent = finding.basis.get("incumbent")
    holds = (
        displaced.stage in window.HOLDING
        and displaced.cleared_until is not None
        and window.holds_insured(displaced, today)
    )
    if incumbent != displaced_side and not holds:
        return None
    needed = list(finding.basis.get("lines") or [])
    appoint = engine.retailer_id(proceeds)
    replaces = engine.retailer_id(displaced)
    found = [
        letter
        for letter in letters_for(db, submission)
        if letter.to_broker_id == appoint and letter.from_broker_id in (None, replaces)
    ]
    covering = [letter for letter in found if set(needed) <= set(letter.lines)]
    if any(letter.status == LetterStatus.EFFECTIVE for letter in covering):
        return None
    who = db.get_one(Broker, appoint).name
    pending = next((x for x in covering if x.status == LetterStatus.PENDING), None)
    if pending is not None:
        return (
            f"A broker of record letter for {who} is pending: it takes effect on"
            f" {wording.date_words(pending.effective_on)} unless rescinded"
        )
    partial = next((x for x in found if x.status == LetterStatus.EFFECTIVE), None)
    if partial is not None:
        return (
            f"The letter for {who} covers {_lines(partial.lines)} only; the flag is about"
            f" {_lines(needed)}"
        )
    holder = "the incumbent" if incumbent == displaced_side else "the cleared broker"
    return (
        f"Displacing {holder} needs an effective broker of record letter appointing {who}"
        f" for {_lines(needed)}"
    )
