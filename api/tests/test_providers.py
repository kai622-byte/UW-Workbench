"""The two extraction slots, and switching a slot by configuration alone."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from app.config import get_settings
from app.enums import DocumentType, ExtractionSlot, RunStatus, Stage
from app.extraction import placeholder, registry
from app.extraction.builtin import loss_runs, submission_documents
from app.intake import pipeline
from app.models import Document, ExtractionRun, Fact, Submission
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

Upload = Callable[..., dict[str, Any]]
Configure = Callable[..., None]


@pytest.fixture
def configure(monkeypatch: pytest.MonkeyPatch) -> Iterator[Configure]:
    """Change the provider configuration the way an operator would: environment variables."""

    def _configure(**slots: str) -> None:
        for slot, name in slots.items():
            monkeypatch.setenv(f"EXTRACTION_PROVIDER_{slot.upper()}", name)
        get_settings.cache_clear()

    yield _configure
    monkeypatch.undo()
    get_settings.cache_clear()


def test_each_slot_has_the_built_in_function_and_the_placeholder() -> None:
    assert set(registry.PROVIDERS[ExtractionSlot.LOSS_RUNS]) == {"builtin", "in-house"}
    assert set(registry.PROVIDERS[ExtractionSlot.SUBMISSION_DOCUMENTS]) == {
        "builtin",
        "in-house",
        "application-cells",
    }
    assert registry.provider_for(ExtractionSlot.SUBMISSION_DOCUMENTS) == (
        "builtin",
        submission_documents.extract,
    )
    assert registry.provider_for(ExtractionSlot.LOSS_RUNS) == ("builtin", loss_runs.extract)
    assert registry.SLOT_FOR_TYPE == {
        DocumentType.APPLICATION: ExtractionSlot.SUBMISSION_DOCUMENTS,
        DocumentType.STATEMENT_OF_VALUES: ExtractionSlot.SUBMISSION_DOCUMENTS,
        DocumentType.NAMED_INSURED_SCHEDULE: ExtractionSlot.SUBMISSION_DOCUMENTS,
        DocumentType.VEHICLE_SCHEDULE: ExtractionSlot.SUBMISSION_DOCUMENTS,
        DocumentType.LOSS_RUN: ExtractionSlot.LOSS_RUNS,
    }


def test_configuration_alone_switches_a_slot(configure: Configure) -> None:
    configure(loss_runs="in-house")
    assert registry.provider_for(ExtractionSlot.LOSS_RUNS) == (
        "in-house",
        placeholder.extract_loss_run,
    )
    # The other slot is configured separately and is unchanged.
    assert registry.provider_for(ExtractionSlot.SUBMISSION_DOCUMENTS)[0] == "builtin"

    configure(submission_documents="in-house", loss_runs="builtin")
    assert registry.provider_for(ExtractionSlot.SUBMISSION_DOCUMENTS) == (
        "in-house",
        placeholder.extract_submission_document,
    )
    assert registry.provider_for(ExtractionSlot.LOSS_RUNS)[0] == "builtin"


def test_an_unknown_provider_name_is_an_error_that_names_the_choices(
    configure: Configure,
) -> None:
    configure(loss_runs="does-not-exist")
    with pytest.raises(LookupError, match="known: builtin, in-house"):
        registry.provider_for(ExtractionSlot.LOSS_RUNS)


def test_the_pipeline_runs_the_same_with_the_placeholder_in_the_loss_run_slot(
    configure: Configure,
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
) -> None:
    configure(loss_runs="in-house")
    config = client.get("/api/intake/config", headers=sign_in("priya")).json()
    assert {s["slot"]: s["provider"] for s in config["slots"]} == {
        "submission_documents": "builtin",
        "loss_runs": "in-house",
    }

    email = upload(inbox.standard)
    submission = db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))
    runs = {
        r.slot: r
        for r in db.scalars(
            select(ExtractionRun).where(ExtractionRun.submission_id == submission.id)
        )
    }

    # The loss run went to the placeholder: a run was recorded under its name and version,
    # its (empty) output was kept and checked, and the gap was sent to a person.
    placeholder_run = runs[ExtractionSlot.LOSS_RUNS]
    assert placeholder_run.provider == "in-house"
    assert placeholder_run.provider_version == "placeholder"
    assert placeholder_run.status == RunStatus.SUCCEEDED
    assert placeholder_run.raw_output == {
        "provider": "in-house",
        "version": "placeholder",
        "values": [],
    }
    assert [f["code"] for f in placeholder_run.findings] == ["no_values"]
    assert submission.losses == []
    assert email["status"] == "needs_review"
    assert [a["code"] for a in email["attention"]] == ["nothing_read"]
    # The built-in model was not asked to read the loss run.
    assert "extract.loss_run" not in model.calls and model.calls.count("spreadsheet.map") <= 1

    # The other slot still used the built-in provider.
    assert runs[ExtractionSlot.SUBMISSION_DOCUMENTS].provider == "builtin"
    providers = set(db.scalars(select(Fact.provider).where(Fact.submission_id == submission.id)))
    assert providers == {"builtin"}
    # Not every document was read, so the submission has not moved on.
    assert submission.stage == Stage.RECEIVED


def test_switching_back_and_reading_again_fills_the_gap(
    configure: Configure,
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
) -> None:
    configure(loss_runs="in-house")
    email = upload(inbox.standard)
    loss_run = next(d for d in email["documents"] if d["type"] == "loss_run")
    truth, _ = inbox.truth(inbox.standard.submission_references[0])

    configure(loss_runs="builtin")
    url = f"/api/documents/{loss_run['id']}/extract"
    assert client.post(url, headers=sign_in("ignatius")).status_code == 403
    assert client.post(url, headers=sign_in("dexter")).status_code == 202

    db.expire_all()
    submission = db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))
    assert len(submission.losses) == len(truth.losses)
    assert submission.stage == Stage.EXTRACTED
    runs = db.scalars(
        select(ExtractionRun)
        .where(ExtractionRun.document_id == uuid.UUID(loss_run["id"]))
        .order_by(ExtractionRun.started_at)
    ).all()
    # Both runs are kept: which provider said what stays on the record.
    assert [(r.provider, r.value_count > 0) for r in runs] == [
        ("in-house", False),
        ("builtin", True),
    ]

    # Read once with values, it is not read again: a new file is asked for (DP20).
    again = client.post(url, headers=sign_in("dexter"))
    assert again.status_code == 409
    assert "upload it again as a new file" in again.json()["detail"]
    db.expire_all()
    assert len(db.get_one(Document, uuid.UUID(loss_run["id"])).runs) == 2
    # A second request that passed the check before the first read finished: the job
    # checks again under its lock and reads nothing.
    pipeline.reread_document(db, db.get_one(Document, uuid.UUID(loss_run["id"])))
    db.flush()
    db.expire_all()
    assert len(db.get_one(Document, uuid.UUID(loss_run["id"])).runs) == 2
