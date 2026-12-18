"""Intake work done when the API starts.

- Emails left half-worked (status "received") are carried on with. A review link
  sleeps when nobody uses it, and can be put to sleep in the middle of reading an
  email; every pipeline step can be run again, so the next start finishes the job.
- On the first start of an empty intake, the synthetic sample inbox can be taken
  in, so a review link opens with emails and documents already read.

Both are off unless switched on in configuration, and both run after the API has
started answering, one email at a time.
"""

from __future__ import annotations

import logging
import threading
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_sessionmaker
from app.enums import EmailSource, EmailStatus
from app.intake import jobs, pipeline
from app.models import InboundEmail, Organisation

log = logging.getLogger(__name__)

# The seeded book is submissions 1 to 50; the sample inbox brings eight of those after it
# whose lines come by email (general liability, excess, property): `sample_inbox` chooses.
SEEDED = 50
SAMPLE_COUNT = 40


def load_sample_inbox(db: Session, seed: int = 20261114) -> int:
    """Store the sample emails for the first organisation if it has received none yet.
    Returns how many were stored. They are worked afterwards, like any received email."""
    from uw_synth import generate
    from uw_synth.cli import sample_inbox

    organisation = db.scalars(select(Organisation).order_by(Organisation.created_at)).first()
    if organisation is None:
        return 0
    received = db.scalar(
        select(func.count())
        .select_from(InboundEmail)
        .where(InboundEmail.organisation_id == organisation.id)
    )
    if received:
        return 0
    dataset = generate(seed=seed, as_of=datetime.now(UTC).date(), count=SEEDED + SAMPLE_COUNT)
    stored = 0
    for email in sample_inbox(dataset, SEEDED):
        _, created = pipeline.receive_email(db, organisation.id, email.data, EmailSource.MAILBOX)
        stored += int(created)
    return stored


def unfinished(db: Session) -> list[uuid.UUID]:
    """Emails stored but not yet worked, oldest first, so a reply follows its original."""
    return list(
        db.scalars(
            select(InboundEmail.id)
            .where(InboundEmail.status == EmailStatus.RECEIVED)
            .order_by(InboundEmail.received_at, InboundEmail.created_at)
        )
    )


def run() -> None:
    settings = get_settings()
    try:
        if settings.sample_inbox_on_first_start:
            with get_sessionmaker()() as db:
                stored = load_sample_inbox(db)
                db.commit()
            if stored:
                log.info("stored %d sample emails", stored)
        if settings.sample_inbox_on_first_start or settings.intake_resume_on_start:
            with get_sessionmaker()() as db:
                waiting = unfinished(db)
            for email_id in waiting:
                jobs.process_in_new_session(email_id)
    except Exception:
        log.exception("intake work at start-up stopped")


def start_in_background() -> None:
    settings = get_settings()
    if settings.sample_inbox_on_first_start or settings.intake_resume_on_start:
        threading.Thread(target=run, name="intake-startup", daemon=True).start()
