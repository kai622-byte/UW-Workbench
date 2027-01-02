"""The hit ratios behind a score count every file of the office, also in a scoring begun by a
person who sees only their own files (depth contract 20.3)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from app import approval, clock
from app.auth import cases
from app.enums import Evidence, Line, RoleKey, SpottedFlagStatus
from app.guide import playbook
from app.models import (
    GuidePassage,
    Loss,
    Score,
    ScoreSettings,
    SpottedFlag,
    Submission,
    User,
)
from app.triage import bind_model, hit_ratio, run
from app.triage.score import current_score
from sqlalchemy import event, select
from sqlalchemy.orm import ORMExecuteState, Session
from test_after_a_deletion import Office
from test_after_a_deletion import office as office
from test_ingestion import key as key
from test_limited_reader import through_gateway
from test_needs_you import Book
from test_needs_you import book as book
from test_score import statements_sent
from uw_synth.inputs import LIKELIHOOD_MODEL

Person = Callable[[RoleKey], User]
PARTS = {"flags": 60, "hit_ratio": 40, "likelihood_to_bind": 0, "profitability": 0}


class Limited:
    """A file of Priya's, whose clicks come from a session that finds only Priya's files."""

    def __init__(self, book: Book, office: Office, file: Submission) -> None:
        self.book, self.office, self.file, self.db = book, office, file, book.db
        office.headers = book.reader
        self.email = office.adds(file, office.values({"contents_value": 90_000}))

    def score(self) -> Score:
        self.db.expire_all()
        score = current_score(self.db, self.file)
        assert score is not None
        return score

    def shows(self) -> dict[str, Any]:
        """The likelihood to bind on their page, with the records behind it."""
        likely: dict[str, Any] = self.office.page(self.file, "/triage")["likelihood_to_bind"]
        return likely

    @contextmanager
    def session(self, *, restricted: bool) -> Iterator[Session]:
        with Session(bind=self.db.connection(), join_transaction_mode="create_savepoint") as own:
            if restricted:
                cases.restrict(own, own.get_one(User, self.book.uw.id))
            yield own

    def posts(self, to: str, **data: Any) -> dict[str, Any]:
        url = f"/api/submissions/{self.file.id}/{to}"
        done = self.book.client.post(url, headers=self.office.headers, json=data)
        assert done.is_success, done.text
        answer: dict[str, Any] = done.json()
        return answer

    def flag(self, **source: Any) -> SpottedFlag:
        """A flag that the AI check spotted in `source`, under the approved playbook."""
        file = self.file
        version = playbook.current(self.db, file.organisation_id)
        assert version is not None
        passage = select(GuidePassage.id).where(GuidePassage.version_id == version.id)
        flag = SpottedFlag(
            organisation_id=file.organisation_id, submission_id=file.id, version_id=version.id,
            passage_id=self.db.scalars(passage).first(), quote="Frayed wiring",
            evidence=Evidence.VERIFIED, statement="Old wiring", model="stand-in",
            prompt_version="playbook-spot-1", is_current=True, status=SpottedFlagStatus.RECORDED,
            **source,
        )  # fmt: skip
        self.db.add(flag)
        self.db.flush()
        return flag


@pytest.fixture
def limited(book: Book, office: Office, person: Person, monkeypatch: pytest.MonkeyPatch) -> Limited:
    """Every reader of the counts at work: the hit ratio is a part of the score and a
    likelihood model is approved."""
    db, file = book.db, book.assign(35)
    book.post(file, "triage/move-to-review")
    for row in db.scalars(select(ScoreSettings).where(ScoreSettings.components.is_not(None))):
        row.components = [{"key": k, "on": w > 0, "weight": w} for k, w in PARTS.items()]
    owner = person(RoleKey.CONFIGURATION_OWNER)
    model = bind_model.load(db, owner, LIKELIHOOD_MODEL.read_bytes(), "model.json")
    asked = approval.submit(db, owner, model)
    approval.approve(db, person(RoleKey.CONFIGURATION_APPROVER), model, expected_round=asked.round)
    at = Limited(book, office, file)
    run.rescore(db, file)
    office.headers = through_gateway(book.client, monkeypatch, db, book.uw)
    return at


def _confirms(at: Limited) -> None:
    at.office.confirms(at.file, "building_value")


def _corrects(at: Limited) -> None:
    at.office.corrects(at.file, "building_value", "1234567")


def _enters_a_value(at: Limited) -> None:
    at.posts("values", path="coverage.property.expiring_premium", value="12000")


def _drops_a_line(at: Limited) -> None:
    at.posts("triage/drop-line", line=Line.PROPERTY, reason="Placed elsewhere")


def _restores_a_line(at: Limited) -> None:
    _drops_a_line(at)
    at.posts("triage/restore-line", line=Line.PROPERTY)


def _leaves_a_claim_out(at: Limited) -> None:
    claim = at.db.scalars(select(Loss.id).where(Loss.submission_id == at.file.id)).first()
    at.posts(f"claims/{claim}/exclude", excluded=True, reason="Not theirs")


def _adds_a_claim(at: Limited) -> None:
    at.posts("claims", claim_number="4471-B", line=Line.GENERAL_LIABILITY)


def _fetches_grades(at: Limited) -> None:
    at.posts("property/grades")


def _decides_a_flag(at: Limited) -> None:
    at.posts(f"flags/{at.flag(document_id=at.file.documents[0].id, page=1).id}/confirm")


def _hides_what_a_flag_rests_on(at: Limited) -> None:
    finding = at.posts("outside/workplace-safety")["findings"][0]["id"]
    at.flag(outside_finding_id=uuid.UUID(finding))
    at.posts(f"outside/findings/{finding}/hide", hidden=True, reason="Another firm")


def _deletes_an_email(at: Limited) -> None:
    at.office.deletes(at.email)


@pytest.mark.parametrize(
    "click",
    [
        _confirms,
        _corrects,
        _enters_a_value,
        _drops_a_line,
        _restores_a_line,
        _leaves_a_claim_out,
        _adds_a_claim,
        _fetches_grades,
        _decides_a_flag,
        _hides_what_a_flag_rests_on,
        _deletes_an_email,
    ],
)
def test_a_persons_own_click_counts_as_the_background_does(
    limited: Limited, click: Callable[[Limited], None]
) -> None:
    before = limited.score()
    click(limited)
    theirs, shown = limited.score(), limited.shows()
    assert theirs.id != before.id, "it was not worked out again"
    run.rerun_kept(limited.db, limited.file)
    everyone = limited.score()
    assert (theirs.value, theirs.factors) == (everyone.value, everyone.factors)
    assert shown == limited.shows()
    # The files they see would have given another record.
    with limited.session(restricted=True) as own:
        org = limited.file.organisation_id
        seen = hit_ratio.counts_by_broker(own, org, clock.today(own, org))
    assert shown["hit_ratio"]["quotes"] > seen[limited.file.broker_id].quotes


def test_only_totals_are_asked_of_the_whole_office(
    limited: Limited, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing of a file they may not open is read for their click, so none can be shown."""
    asked: list[tuple[str, ...]] = []
    whole_office = cases.whole_office

    def note(state: ORMExecuteState) -> None:
        asked.append(tuple(state.statement.selected_columns.keys()))  # type: ignore[attr-defined]

    @contextmanager
    def watched(db: Session, **how: bool) -> Iterator[Session]:
        with whole_office(db, **how) as book:
            assert book is not db
            event.listen(book, "do_orm_execute", note)
            yield book

    monkeypatch.setattr(cases, "whole_office", watched)
    # Its office is then its producer's, and the scoring asks for that one's name as well.
    limited.file.office_id = None
    _corrects(limited)
    # For each broker, office or industry type: how many quotes, bound and synthetic.
    assert set(asked) == {("key", "quotes", "binds", "synthetic")}


def test_counting_the_whole_office_asks_no_more_of_the_database(limited: Limited) -> None:
    def asked(*, restricted: bool) -> int:
        with limited.session(restricted=restricted) as own:
            file = own.get_one(Submission, limited.file.id)
            with statements_sent(limited.db) as sent:
                assert run.rerun_kept(own, file)
            return len(sent)

    assert asked(restricted=True) == asked(restricted=False)
