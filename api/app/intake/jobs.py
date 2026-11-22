"""Run intake work after the request that started it has answered.

For now this is an in-process background task with its own database session.
Each step of the pipeline records what it has done, so work interrupted by a
restart is picked up by retrying the email. Email from the central mailbox is
worked by the scheduled mailbox check (`app.intake.poll`) the same way. A durable
queue can replace both if volume demands it (plan section 6).
"""

from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import BackgroundTasks, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.background import after_response
from app.db import get_sessionmaker
from app.enums import EmailStatus
from app.intake import pipeline
from app.models import Document, InboundEmail

log = logging.getLogger(__name__)


def _one_at_a_time(db: Session, organisation_id: uuid.UUID) -> None:
    """Hold the organisation's intake lock until this transaction ends.

    Two emails worked at once could take the same submission reference, and a follow-up
    could be read before the email it replies to has opened its submission. Working one
    organisation's intake in order avoids both, across every API process.
    """
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"intake:{organisation_id}"}
    )
    db.expire_all()


def process_in_new_session(email_id: uuid.UUID) -> None:
    with get_sessionmaker()() as db:
        try:
            found = db.get(InboundEmail, email_id)
            if found is None:
                return  # deleted before its turn came
            _one_at_a_time(db, found.organisation_id)
            email = db.get(InboundEmail, email_id)
            if email is None:
                return  # deleted while waiting for the lock
            pipeline.process_email(db, email)
            db.commit()
        except Exception as exc:
            log.exception("intake failed for email %s", email_id)
            db.rollback()
            email = db.get(InboundEmail, email_id)
            if email is None:
                return
            email.status = EmailStatus.FAILED
            email.attention = [
                {"code": "failed", "message": f"Intake stopped unexpectedly: {type(exc).__name__}"}
            ]
            db.commit()


def reread_in_new_session(document_id: uuid.UUID) -> None:
    with get_sessionmaker()() as db:
        try:
            found = db.get(Document, document_id)
            if found is None:
                return
            _one_at_a_time(db, found.organisation_id)
            document = db.get(Document, document_id)
            if document is None:
                return
            pipeline.reread_document(db, document)
            db.commit()
        except Exception:
            log.exception("re-reading document %s failed", document_id)
            db.rollback()


class Scheduler:
    """Schedules intake work to run after the response. Tests replace it to run inline.

    The work runs in a session of its own, so an endpoint commits what it has written
    before it schedules anything.
    """

    def __init__(self, background: BackgroundTasks) -> None:
        self._background = background

    def email(self, email_id: uuid.UUID) -> None:
        after_response(self._background, process_in_new_session, email_id, kind="intake")

    def document(self, document_id: uuid.UUID) -> None:
        after_response(self._background, reread_in_new_session, document_id, kind="intake")


def get_scheduler(background: BackgroundTasks) -> Scheduler:
    return Scheduler(background)


IntakeScheduler = Annotated[Scheduler, Depends(get_scheduler)]
