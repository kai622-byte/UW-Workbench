"""What a review link does when it starts: sample emails once, and finishing half-worked mail."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import pytest
from app import storage
from app.config import get_settings
from app.enums import EmailKind, EmailStatus
from app.intake import startup
from app.models import ActivityEvent, InboundEmail
from azure.identity import ManagedIdentityCredential
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_evals.dataset import SampleInbox


def test_the_sample_inbox_is_stored_once_and_waits_to_be_worked(db: Session) -> None:
    assert startup.load_sample_inbox(db) == 9
    emails = db.scalars(select(InboundEmail).order_by(InboundEmail.received_at)).all()
    assert len(emails) == 9
    assert {e.status for e in emails} == {EmailStatus.RECEIVED}
    assert {e.kind for e in emails} == {EmailKind.UNKNOWN}
    # The submissions' applications and loss runs, and a statement of values for each
    # with property; one loss run arrives in a later reply.
    inbox = SampleInbox(date.today())
    assert sum(len(e.documents) for e in emails) == sum(len(e.documents) for e in inbox.emails)
    # Stored by the system, not by a person.
    assert (
        db.scalar(
            select(func.count())
            .select_from(ActivityEvent)
            .where(ActivityEvent.action == "email.received", ActivityEvent.actor_user_id.is_(None))
        )
        == 9
    )

    # A second start, or one after people have used intake, takes in nothing more.
    assert startup.load_sample_inbox(db) == 0


def test_unfinished_emails_are_worked_oldest_first(db: Session) -> None:
    startup.load_sample_inbox(db)
    waiting = startup.unfinished(db)
    assert len(waiting) == 9
    dates = [db.get_one(InboundEmail, i).received_at for i in waiting]
    assert dates == sorted(dates)
    # A reply comes after the email it replies to.
    subjects = [db.get_one(InboundEmail, i).subject for i in waiting]
    reply = next(i for i, subject in enumerate(subjects) if subject.startswith("RE: "))
    assert subjects.index(subjects[reply].removeprefix("RE: ")) < reply

    first = db.get_one(InboundEmail, waiting[0])
    first.status = EmailStatus.NEEDS_REVIEW
    db.flush()
    assert first.id not in startup.unfinished(db)


@pytest.fixture
def account_url(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "")
    monkeypatch.setenv("AZURE_STORAGE_ACCOUNT_URL", "https://uwwbreview.blob.core.windows.net")
    monkeypatch.setenv("AZURE_STORAGE_CONTAINER", "documents-m1")
    monkeypatch.setenv("AZURE_CLIENT_ID", "00000000-0000-0000-0000-000000000001")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def test_with_an_account_url_storage_signs_in_as_the_apps_identity(account_url: None) -> None:
    container = storage.get_container()
    assert container is not None
    assert container.url == "https://uwwbreview.blob.core.windows.net/documents-m1"
    assert isinstance(container.credential, ManagedIdentityCredential)
    assert isinstance(storage.get_store(), storage.BlobStore)


def test_with_nothing_configured_files_go_to_a_local_folder() -> None:
    assert storage.get_container() is None
    assert isinstance(storage.get_store(), storage.LocalStore)
