"""Seed step: the expected playbook, uploaded, loaded, confirmed, submitted and approved
through this lane's own functions, as two people would (depth contract D4); then the
book in review read for its "look for" passages.

The CUO uploads the owner's invented playbook and, in place of drafting, loads its
expected flags (`playbook-flags.xlsx`, derived from the playbook and its answer key) onto
its passages; confirms them and submits; the head of the profit centre approves. The book
in review is read only from recorded responses, never by calling a model; where none is
recorded, nothing is read (tests read with the answer-key stand-in themselves).
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from uw_synth.inputs import PLAYBOOK, PLAYBOOK_FLAGS

from app import approval, llm
from app.config import get_settings
from app.enums import ConfigKind, Decision, RoleKey, Stage
from app.guide import playbook, spotting, upload
from app.models import Submission
from app.rules import versions
from app.seed.context import SeedContext


def run(context: SeedContext) -> None:
    db, org = context.db, context.organisation
    owner = context.holder(RoleKey.CONFIGURATION_OWNER)
    approver = context.holder(RoleKey.CONFIGURATION_APPROVER)
    version = upload.upload(
        db, owner, PLAYBOOK.name, None, PLAYBOOK.read_bytes(), ConfigKind.PLAYBOOK
    )
    playbook.load_expected(db, owner, version, PLAYBOOK_FLAGS.read_bytes(), PLAYBOOK_FLAGS.name)
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    approval.submit(db, owner, version, "The expected flags from the playbook")
    approval.approve(db, approver, version)
    db.flush()

    settings = get_settings()
    client = llm.RecordedModelClient(Path(settings.model_recordings_dir), settings.model_name)
    for submission in db.scalars(
        select(Submission)
        .where(Submission.organisation_id == org.id, Submission.stage == Stage.IN_REVIEW)
        .order_by(Submission.reference)
    ):
        try:
            reading = spotting.read(db, submission, version, client=client)
        except llm.ModelUnavailable:
            continue
        if reading is not None and (reading.kept or reading.not_found):
            spotting.rescore(db, submission)
    db.flush()
