"""Take in whatever is waiting in the mailbox.

    python -m app.intake.poll              # once
    python -m app.intake.poll --every 60   # keep polling, every 60 seconds

The mailbox is the local folder in `MAILBOX_DIR` until Microsoft Graph is
connected (see `app.intake.mailbox`).
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_sessionmaker
from app.enums import EmailSource
from app.intake import pipeline
from app.intake.emails import NotAnEmail
from app.intake.mailbox import DirectoryMailbox, Mailbox
from app.models import Organisation

log = logging.getLogger(__name__)


def poll_once(db: Session, mailbox: Mailbox, organisation: Organisation) -> int:
    """Store and work every waiting message. Returns how many were new."""
    taken = 0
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
            pipeline.process_email(db, email)
            taken += 1
        # Committed before it is acknowledged: a crash in between fetches the message
        # again, and the same bytes are never stored twice.
        db.commit()
        mailbox.acknowledge(message)
    return taken


def main() -> None:
    parser = argparse.ArgumentParser(description="Take in email waiting in the mailbox.")
    parser.add_argument("--every", type=int, default=0, help="seconds between polls; 0 runs once")
    parser.add_argument(
        "--organisation", default=None, help="organisation slug; default the only one"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    mailbox = DirectoryMailbox(Path(get_settings().mailbox_dir))
    while True:
        with get_sessionmaker()() as db:
            query = select(Organisation)
            if args.organisation:
                query = query.where(Organisation.slug == args.organisation)
            organisation = db.scalars(query.order_by(Organisation.created_at)).first()
            if organisation is None:
                raise SystemExit("No organisation found; seed the database first")
            taken = poll_once(db, mailbox, organisation)
        print(f"Took in {taken} new email(s) from {get_settings().mailbox_dir}")
        if not args.every:
            return
        time.sleep(args.every)


if __name__ == "__main__":
    main()
