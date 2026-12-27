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
import os
import sys
import time
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import listeners
from app.db import get_sessionmaker
from app.enums import EmailSource
from app.intake import jobs, pipeline, startup
from app.intake.emails import NotAnEmail
from app.intake.mailbox import Mailbox, from_settings
from app.models import MailboxStatus, Organisation

log = logging.getLogger(__name__)

# How long a check waits for the work its emails caused. Clearance and triage take seconds;
# reading a late document for the playbook asks the model.
FOLLOW_ON_SECONDS = 600


class NotTakenIn(Exception):
    """Some messages could not be taken in. The others were; these stay in the inbox."""

    def __init__(self, new: list[uuid.UUID], failed: list[str]) -> None:
        self.new = new
        self.failed = failed
        super().__init__(
            f"{len(failed)} message(s) could not be taken in and were left in the inbox"
        )


def poll_once(db: Session, mailbox: Mailbox, organisation: Organisation) -> list[uuid.UUID]:
    """Store every waiting message unchanged and take it out of the mailbox's inbox.
    Returns the ids of the emails that were new; working them is the caller's step.

    A message that cannot be stored does not stop the ones behind it: it is left in the
    inbox, unacknowledged, and `NotTakenIn` is raised at the end, after the others."""
    new: list[uuid.UUID] = []
    failed: list[str] = []
    for message in mailbox.fetch():
        try:
            email, created = pipeline.receive_email(
                db, organisation.id, message.raw, EmailSource.MAILBOX
            )
        except NotAnEmail:
            log.warning("skipping %s: not an email", message.key)
            mailbox.acknowledge(message)
            continue
        except Exception:
            db.rollback()
            log.exception("could not take in %s; it stays in the inbox", message.key)
            failed.append(message.key)
            continue
        if created:
            new.append(email.id)
        # Committed before it is acknowledged: a crash in between fetches the message
        # again, and the same bytes are never stored twice.
        db.commit()
        mailbox.acknowledge(message)
    if failed:
        raise NotTakenIn(new, failed)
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
    except NotTakenIn as exc:
        # The rest came in: record the count and the problem, and work what came in.
        new = exc.new
        _record(db, organisation, address, len(new), str(exc))
        for email_id in startup.unfinished(db):
            work(email_id)
        return len(new)
    except Exception as exc:
        db.rollback()
        _record(db, organisation, address, 0, f"{type(exc).__name__}: {exc}"[:1000])
        raise
    _record(db, organisation, address, len(new), None)
    for email_id in startup.unfinished(db):
        work(email_id)
    return len(new)


def _finish_follow_on() -> None:
    """The check is over when its emails are cleared and triaged, not when they are read."""
    until = time.monotonic() + FOLLOW_ON_SECONDS
    while unfinished := list(listeners.unfinished.values()):
        if time.monotonic() >= until:
            for item in unfinished:
                log.error("gave up on %s for submission %s", item.target, item.submission_id)
            # An ordinary end waits for these threads without a limit. A forced one prints no
            # traceback, so a check that had failed says so here.
            log.error("ended by force after %d s", FOLLOW_ON_SECONDS, exc_info=sys.exception())
            os._exit(1)
        time.sleep(0.1)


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
        finally:
            if not args.every:
                _finish_follow_on()
        if not args.every:
            return
        time.sleep(args.every)


if __name__ == "__main__":
    main()
