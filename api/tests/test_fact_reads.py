"""The two readers keep one set of inputs for just one submission and one run."""

from __future__ import annotations

import re
from typing import Any

import pytest
from app.enums import Stage
from app.fact_reads import SubmissionFacts
from app.key_figures import key_figures
from app.models import Submission
from app.rules.values import Reader
from app.triage import run
from sqlalchemy import event, select
from sqlalchemy.orm import Session


@pytest.mark.parametrize("scoring", [False, True])
def test_inputs_are_loaded_once_per_read(db: Session, scoring: bool) -> None:
    submission = db.scalars(
        select(Submission).where(Submission.stage == Stage.TRIAGED).order_by(Submission.reference)
    ).first()
    assert submission is not None
    statements: list[str] = []

    def count_reads(conn: Any, cursor: Any, sql: str, *args: Any) -> None:
        if re.search(r"\bFROM fact\b", sql):
            statements.append(sql)

    connection = db.connection()
    event.listen(connection, "before_cursor_execute", count_reads)
    try:
        if scoring:
            assert run.rescore(db, submission) is not None
        else:
            key_figures(db, submission)
    finally:
        event.remove(connection, "before_cursor_execute", count_reads)
    assert len(statements) == 1
    assert "fact.original_value" not in statements[0]
    assert ("fact.value" in statements[0]) is scoring
    assert ("fact.flags" in statements[0]) is not scoring


def test_fact_rows_cannot_be_reused_for_another_submission(db: Session) -> None:
    first, second = db.scalars(select(Submission).limit(2)).all()
    facts = SubmissionFacts.load(db, first)
    with pytest.raises(ValueError, match="different submission"):
        Reader(db, second, None, facts=facts)
