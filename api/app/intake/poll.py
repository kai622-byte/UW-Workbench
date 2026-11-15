"""Take in whatever is waiting in the mailbox.

    python -m app.intake.poll              # once
    python -m app.intake.poll --every 60   # keep polling, every 60 seconds

The mailbox is the central submissions mailbox through Microsoft Graph when
`INTAKE_MAILBOX` is set, and the local folder in `MAILBOX_DIR` otherwise (see
`app.intake.mailbox`). On Azure a scheduled job runs one check every two minutes.
"""

from __future__ import annotations

import argparse
import logging
import time
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import get_sessionmaker
from app.enums import EmailSource
from app.intake import jobs, pipeline, startup
from app.intake.emails import NotAnEmail
from app.intake.mailbox import Mailbox, from_settings
from app.models import MailboxStatus, Organisation

log = logging.getLogger(__name__)


def poll_once(db: Session, mailbox: Mailbox, organisation: Organisation) -> list[uuid.UUID]:
    """Store every waiting message unchanged and take it out of the mailbox's inbox.
    Returns the ids of the emails that were new; working them is the caller's step."""
    new: list[uuid.UUID] = []
    for message in mailbox.fetch():
        try:
            email, created = pipeline.receive_email(
                db, organisation.id, message.raw, EmailSource.MAILBOX
            )
        except NotAnEmail:
            log.warning("skipping %s: not an email", message.key)
            mailbox.acknowledge(message)
            continue
        if created:
            new.append(email.id)
        # Committed before it is acknowledged: a crash in between fetches the message
        # again, and the same bytes are never stored twice.
        db.commit()
        mailbox.acknowledge(message)
    return new


def _record(
    db: Session, organisation: Organisation, address: str, taken: int, error: str | None
) -> None:
    status = db.scalar(
        select(MailboxStatus).where(
            MailboxStatus.organisation_id == organisation.id, MailboxStatus.address == address
        )
    )
    if status is None:
        status = MailboxStatus(organisation_id=organisation.id, address=address)
        db.add(status)
    now = datetime.now(UTC)
    status.checked_at = now
    status.taken = taken
    status.error = error
    if taken:
        status.last_taken_at = now
    db.commit()


def check(
    organisation_slug: str | None = None,
    *,
    mailbox: Mailbox | None = None,
    sessions: Callable[[], AbstractContextManager[Session]] | None = None,
    work: Callable[[uuid.UUID], None] = jobs.process_in_new_session,
) -> int:
    """One check: take in what is waiting, then work every email not worked yet (the new
    ones, and any a stopped run left behind). Returns how many emails were new."""
    with (sessions or get_sessionmaker())() as db:
        query = select(Organisation)
        if organisation_slug:
            query = query.where(Organisation.slug == organisation_slug)
        organisation = db.scalars(query.order_by(Organisation.created_at)).first()
        if organisation is None:
            raise SystemExit("No organisation found; seed the database first")
        # One check at a time: the next scheduled check may start while a long one is
        # still reading. It finds the lock taken and leaves the work to the first.
        key = {"key": f"mailbox:{organisation.id}"}
        if not db.scalar(text("SELECT pg_try_advisory_lock(hashtext(:key))"), key):
            log.info("another check is still running")
            return 0
        try:
            return _check_locked(db, organisation, mailbox, work)
        finally:
            db.rollback()
            db.execute(text("SELECT pg_advisory_unlock(hashtext(:key))"), key)
            db.commit()


def _check_locked(
    db: Session,
    organisation: Organisation,
    mailbox: Mailbox | None,
    work: Callable[[uuid.UUID], None],
) -> int:
    address = "mailbox"
    try:
        mailbox = mailbox or from_settings()
        address = mailbox.address
        new = poll_once(db, mailbox, organisation)
    except Exception as exc:
        db.rollback()
        _record(db, organisation, address, 0, f"{type(exc).__name__}: {exc}"[:1000])
        raise
    _record(db, organisation, address, len(new), None)
    for email_id in startup.unfinished(db):
        work(email_id)
    return len(new)


def main() -> None:
    parser = argparse.ArgumentParser(description="Take in email waiting in the mailbox.")
    parser.add_argument("--every", type=int, default=0, help="seconds between checks; 0 runs once")
    parser.add_argument(
        "--organisation", default=None, help="organisation slug; default the only one"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            taken = check(args.organisation)
            log.info("took in %d new email(s)", taken)
        except Exception:
            if not args.every:
                raise
            log.exception("checking the mailbox failed; trying again in %ss", args.every)
        if not args.every:
            return
        time.sleep(args.every)


if __name__ == "__main__":
    main()
