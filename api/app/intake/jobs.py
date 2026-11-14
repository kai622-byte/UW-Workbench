"""Run intake work after the request that started it has answered.

For now this is an in-process background task with its own database session.
Each step of the pipeline records what it has done, so work interrupted by a
restart is picked up by retrying the email. A durable queue replaces this when
mailbox polling goes live.
"""

from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import BackgroundTasks, Depends

from app.db import get_sessionmaker
from app.enums import EmailStatus
from app.intake import pipeline
from app.models import Document, InboundEmail

log = logging.getLogger(__name__)


def process_in_new_session(email_id: uuid.UUID) -> None:
    with get_sessionmaker()() as db:
        try:
            email = db.get_one(InboundEmail, email_id)
            pipeline.process_email(db, email)
            db.commit()
        except Exception as exc:
            log.exception("intake failed for email %s", email_id)
            db.rollback()
            email = db.get_one(InboundEmail, email_id)
            email.status = EmailStatus.FAILED
            email.attention = [
                {"code": "failed", "message": f"Intake stopped unexpectedly: {type(exc).__name__}"}
            ]
            db.commit()


def reread_in_new_session(document_id: uuid.UUID) -> None:
    with get_sessionmaker()() as db:
        try:
            pipeline.reread_document(db, db.get_one(Document, document_id))
            db.commit()
        except Exception:
            log.exception("re-reading document %s failed", document_id)
            db.rollback()


class Scheduler:
    """Schedules intake work to run after the response. Tests replace it to run inline."""

    def __init__(self, background: BackgroundTasks) -> None:
        self._background = background

    def email(self, email_id: uuid.UUID) -> None:
        self._background.add_task(process_in_new_session, email_id)

    def document(self, document_id: uuid.UUID) -> None:
        self._background.add_task(reread_in_new_session, document_id)


def get_scheduler(background: BackgroundTasks) -> Scheduler:
    return Scheduler(background)


IntakeScheduler = Annotated[Scheduler, Depends(get_scheduler)]
