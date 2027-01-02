"""What a later paper's line does on the way to the hand-off, when the file is handed off and
after it, and which of its values "Next" is given (depth contract 15, F3, and 25)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from app.clearance import sanctions
from app.decisions import record_basis
from app.enums import DecisionKind, Stage
from app.models import Document, Fact, InboundEmail, Submission
from app.risk import summary
from app.workflow.moves import move_stage
from sqlalchemy import select, update
from test_after_a_deletion import ALDER, File
from test_after_a_deletion import every_cell as every_cell
from test_after_a_deletion import office as office
from test_after_a_hand_off import RESTS, Desk
from test_after_a_hand_off import asked_behind_a_gateway_too as asked_behind_a_gateway_too
from test_after_a_hand_off import desk as desk
from test_drafts import _periods
from test_ingestion import key as key
from test_needs_you import book as book
from test_papers_that_disagree import ELM, loss_run
from test_settled_by_a_hand_off import (
    above,
    asked,
    logged,
    on_file,
    page,
    settled,
    warned,
)
from test_settled_by_a_hand_off import (
    papers as papers,
)

Row = dict[str, Any]
TAX, DATE = "00-7310002", "2027-06-01"
DIFFERS = "differs from the file in 2 values: effective date and federal tax ID"


def settles(desk: Desk, *fields: str, to: str | None = None) -> None:
    """The underwriter gives their word on these values of the file or its insured."""
    for field in fields:
        fact = desk.book.db.scalars(
            select(Fact).where(
                Fact.submission_id == desk.file.id,
                Fact.subject_type.in_(("submission", "insured")),
                Fact.field == field,
            )
        ).one()
        done = desk.book.client.post(
            f"/api/facts/{fact.id}/{'override' if to else 'confirm'}",
            headers=desk.book.reader,
            json={"value": to, "reason": "The broker said so"} if to else None,
        )
        assert done.is_success, done.text
        desk.book.db.expire_all()


def differing(desk: Desk, **said: str) -> tuple[str, uuid.UUID]:
    """A colleague uploads a paper that says something else; its line and its email."""
    desk.office.headers = desk.book.sign_in("constance")
    said = said or {"insured__tax_id": TAX, "submission__effective_date": DATE}
    paper = desk.office.application(**said)
    email = desk.office.adds(desk.file, paper)
    desk.book.db.refresh(desk.file)
    return paper[0], email


def checks(desk: Desk) -> list[str]:
    """What "Next" is given of contradicted values, here and in an installed copy."""
    here, installed = asked(desk, "/findings")
    assert installed["missing"] == here["missing"]
    found = [m for m in here["missing"] if m["kind"] == "contradicted_value"]
    for item in found:
        assert item["subject_id"] in (str(desk.file.id), str(desk.file.insured_id))
    return [m["label"] for m in found]


def page_of_values(desk: Desk) -> list[Row]:
    here, installed = asked(desk, "/facts")
    assert installed["needs_attention"] == here["needs_attention"]
    found: list[Row] = here["facts"]
    return found


def contradicted(desk: Desk) -> set[str]:
    return {f["field"] for f in page_of_values(desk) if f["contradicted"]}


@pytest.fixture
def told(desk: Desk, every_cell: None) -> tuple[Desk, str, uuid.UUID]:
    """Two values that the underwriter confirmed, and a later paper that gives them otherwise."""
    desk.file.effective_date = desk.day + timedelta(days=40)  # else the list names it too
    with desk.later(0):
        settles(desk, "tax_id", "effective_date")
        name, email = differing(desk)
    return desk, name, email


def test_the_click_settles_a_papers_line_and_logs_it_without_a_value(
    told: tuple[Desk, str, uuid.UUID],
) -> None:
    desk, name, _ = told
    line = f"{name} {DIFFERS}"
    with desk.later():
        assert above(desk) == [line] and warned(desk) == [(line, False)]
        assert page(desk)["warnings"][0]["stays"] is None
        assert contradicted(desk) == {"tax_id", "effective_date"}
        desk.opens()
        assert desk.says() == ("needs_you", "1 item needs attention", [])
        assert desk.book.row(desk.file)["text"] == line
        desk.hands_off()
        said = f"A document {DIFFERS}"
        assert page(desk)["handed_off"]["settled"] == [said]
        entry = logged(desk)
        assert entry["summary"].endswith(f": Ready. 1 warning settled: {said}")
        assert not [word for word in (name, TAX, DATE, "Jun 1") if word in str(entry)]
        # It stays to read, and nothing of it asks any more.
        assert warned(desk) == [settled(desk, line)]
        assert [c["settled"] for c in on_file(desk)["conflicts"]] == [True]
        assert (desk.says(), contradicted(desk), checks(desk)) == (RESTS, set(), [])


def test_reading_again_after_the_hand_off_opens_nothing(
    told: tuple[Desk, str, uuid.UUID],
) -> None:
    desk, name, email = told
    with desk.later():
        desk.hands_off()
        closed = [settled(desk, f"{name} {DIFFERS}")]
    with desk.later():
        paper = desk.book.db.scalars(select(Document).where(Document.filename == name)).one()
        for path in (f"documents/{paper.id}/extract", f"intake/emails/{email}/retry"):
            desk.book.client.post(f"/api/{path}", headers=desk.book.sign_in("constance"))
            desk.book.db.expire_all()
            assert warned(desk) == closed
        assert (desk.says(), contradicted(desk)) == (RESTS, set())
        assert page(desk)["handed_off"]["changed_since"] == []


def test_a_paper_after_the_hand_off_is_open_and_comes_as_news(
    told: tuple[Desk, str, uuid.UUID],
) -> None:
    desk, name, _ = told
    with desk.later():
        desk.hands_off()
        closed = settled(desk, f"{name} {DIFFERS}")
    with desk.later():
        later, _ = differing(desk, insured__tax_id="00-7310003")
        line = f"{later} differs from the file in 1 value: federal tax ID"
        assert warned(desk) == [(line, False), closed]
        assert contradicted(desk) == {"tax_id"}
        group, title, also = desk.says()
        assert (group, title) == ("needs_you", "Email arrived")
        assert not [words for words in also if "attention" in words]
        desk.opens()
        # They have seen it. The line stays on the file, and calls nobody.
        assert desk.says() == RESTS
        assert warned(desk) == [(line, False), closed]


def test_taken_back_the_line_is_open_again_and_an_outcome_leaves_it_settled(
    told: tuple[Desk, str, uuid.UUID],
) -> None:
    desk, name, _ = told
    line = f"{name} {DIFFERS}"
    with desk.later():
        desk.hands_off()
        closed = settled(desk, line)
    with desk.later():
        move_stage(desk.book.db, desk.file, Stage.LOST)
        assert warned(desk) == [closed]
        # The program has no button for this way back.
        move_stage(desk.book.db, desk.file, Stage.IN_REVIEW)
        assert warned(desk) == [(line, False)] and above(desk) == [line]
        assert contradicted(desk) == {"tax_id", "effective_date"}


@pytest.mark.parametrize("goes", ["the paper", "another"])
def test_a_deletion_after_the_hand_off_logs_no_value_and_opens_nothing(
    told: tuple[Desk, str, uuid.UUID], goes: str
) -> None:
    desk, name, email = told
    with desk.later():
        _, other = differing(desk, insured__dba="Elm Works", insured__employees="60")
        line = f"{name} {DIFFERS}"
        assert warned(desk) == [(line, False)]
        desk.hands_off()
        closed = [settled(desk, line)]
    with desk.later():
        desk.office.headers = desk.book.sign_in("constance")
        before = {e["id"] for e in desk.office.log(desk.file)}
        desk.office.deletes(email if goes == "the paper" else other)
        desk.file = desk.book.db.get_one(Submission, desk.file.id)
        assert warned(desk) == ([] if goes == "the paper" else closed)
        new = [e for e in desk.office.log(desk.file) if e["id"] not in before]
        words = (name, TAX, DATE, "Jun 1", "Elm", DIFFERS)
        assert new and not [word for word in words if word in str(new)]
        assert f"A document {DIFFERS}" in logged(desk)["summary"]


def test_next_is_given_each_settled_value_the_decisions_read_until_it_is_looked_at(
    told: tuple[Desk, str, uuid.UUID],
) -> None:
    desk, name, _ = told
    with desk.later():
        assert checks(desk) == [
            "Effective date differs in a later document",
            "Federal tax ID differs in a later document",
        ]
        # It is a question to the underwriter, not to the broker, and no model is told of it.
        asks, _ = asked(desk, "/ask")
        sources = summary.gather(desk.book.db, desk.file).items.values()
        labels = [m["label"] for m in asks["missing"]] + [s.label for s in sources]
        assert labels and not [label for label in labels if "later document" in label]
        settles(desk, "effective_date")
        assert checks(desk) == ["Federal tax ID differs in a later document"]
        assert above(desk) == [f"{name} differs from the file in 1 value: federal tax ID"]
        settles(desk, "tax_id", to="00-7310009")
        assert checks(desk) == []
        assert not [line for line in above(desk) if name in line]


def test_next_is_never_given_a_value_of_a_list_nor_one_that_no_decision_read(
    desk: Desk, every_cell: None
) -> None:
    """A list of buildings is not walked through: its line and the card name it."""
    buildings = [{"building_number": n, "street": "12 Elm St"} for n in range(1, 24)]

    def papers(dba: str, worth: int, built: int) -> list[str]:
        desk.office.headers = desk.book.sign_in("constance")
        said = desk.office.application(insured__dba=dba)
        listed = desk.office.values(
            *({**b, "building_value": worth, "year_built": built} for b in buildings)
        )
        desk.office.adds(desk.file, said, listed)
        desk.book.db.refresh(desk.file)
        return [said[0], listed[0]]

    with desk.later(0):
        papers("Elm Works", 400000, 1990)
        facts = page_of_values(desk)
        came = [f["id"] for f in facts if f["field"] in ("dba", "building_value", "year_built")]
        desk.book.post(desk.file, "facts/confirm", fact_ids=came)
        said, listed = papers("Oak Works", 450000, 1991)
        assert sorted(above(desk)) == [
            f"{said} differs from the file in 1 value: doing business as",
            f"{listed} differs from the file in 46 values: building value (23) and year built (23)",
        ]
        again = [f for f in page_of_values(desk) if f["contradicted"]]
        assert len(again) == len(came) == 47
        assert checks(desk) == []
        # Not even when triage read one of them.
        built = next(uuid.UUID(f["subject_id"]) for f in again if f["field"] == "year_built")
        reads = [("building", built, "year_built")]
        record_basis(desk.book.db, desk.file, DecisionKind.TRIAGE, reads)
        assert checks(desk) == []


def test_the_day_a_paper_came_is_the_same_where_its_email_is_hidden(
    desk: Desk, every_cell: None
) -> None:
    """In an installed copy the underwriter has the file, not the email a colleague uploaded."""
    office, name = desk.office, "application.xlsx"
    with desk.later(0):
        for tax in (TAX, "00-7310003"):
            office.headers = desk.book.sign_in("constance")
            paper = office.application(insured__tax_id=tax)
            office.read[name] = office.read[paper[0]]
            email = office.adds(desk.file, (name, *paper[1:]))
            desk.book.db.execute(
                update(InboundEmail)
                .where(InboundEmail.id == email)
                .values(received_at=InboundEmail.received_at - timedelta(days=int(tax[-1])))
            )
        here, installed = asked(desk, "/documents")

        def days(found: Any) -> list[str]:
            return [d["received"] for d in found if d["filename"] == name]

        assert days(installed) == days(here)
        assert len(set(days(here))) == 2 and all(days(here))


def uploads(desk: Desk, *papers: File) -> uuid.UUID:
    """A colleague's email with these papers. A new name is screened, as it is after a commit."""
    desk.office.headers = desk.book.sign_in("constance")
    email = desk.office.adds(desk.file, *papers)
    sanctions.screen(desk.book.db, desk.file)
    desk.book.db.refresh(desk.file)
    return email


def remarks(desk: Desk, field: str) -> list[str]:
    """What stands at a value of the file or its insured."""
    subjects = str(desk.file.id), str(desk.file.insured_id)
    (found,) = [
        f["flags"]
        for f in page_of_values(desk)
        if f["field"] == field and f["subject_id"] in subjects
    ]
    return found  # type: ignore[no-any-return]


def of_papers(desk: Desk) -> list[tuple[str, bool]]:
    """The file's notes about its papers alone: not that a decision read another value."""
    return [(words, over) for words, over in warned(desk) if "has changed since" not in words]


def test_a_line_the_hand_off_settled_hides_no_sentence_of_a_later_paper(
    desk: Desk, every_cell: None
) -> None:
    """The line and the sentence are about one value. What the hand-off settled is said once;
    what came after it is open, on the file and at the value."""
    office = desk.office
    first = {"insured__legal_name": ALDER, "submission__prior_carrier": "Copperline Casualty"}
    with desk.later(0):
        uploads(desk, office.application(**first))
        revised = office.application(
            insured__legal_name="Alder Works LLC", submission__prior_carrier="Harrow Mutual"
        )
        uploads(desk, revised)
    with desk.later():
        line = f"{revised[0]} differs from the file in 2 values: legal name and current carrier"
        assert of_papers(desk) == [(line, False)]
        desk.hands_off()
        closed = settled(desk, line)
        assert of_papers(desk) == [closed]
        name_at, carrier_at = (remarks(desk, f) for f in ("legal_name", "prior_carrier"))
        assert len(name_at) == len(carrier_at) == 1
    with desk.later():
        uploads(desk, loss_run(desk, insured_name="Alder Group LLC", carrier="Summit Indemnity"))
        name, carrier, *others = of_papers(desk)
        assert others == [closed]
        assert name[0].startswith("The named insured differs: ") and not name[1]
        assert carrier[0].startswith("The current carrier differs: ") and not carrier[1]
        assert remarks(desk, "legal_name") == [*name_at, f"Across documents: {name[0]}"]
        assert remarks(desk, "prior_carrier") == [*carrier_at, f"Across documents: {carrier[0]}"]
        settles(desk, "legal_name", "prior_carrier")
        assert of_papers(desk) == []


CARRIER = {"submission__prior_carrier": "Copperline Casualty"}
# What is on the file at the hand-off, what comes after it, and how the note it opens begins.
LATER: dict[str, tuple[Callable[[Desk], File], Callable[[Desk], File], str]] = {
    "a list names a new premises": (
        lambda d: d.office.application(**ELM),
        lambda d: d.office.values({"location_number": 3, "street": "9 Oak Rd"}),
        "Premises 3 is on statement_of_values-",
    ),
    "an application leaves a premises out": (
        lambda d: d.office.values({"location_number": 3, "street": "9 Oak Rd"}),
        lambda d: d.office.application(**ELM),
        "Premises 3 is on statement_of_values-",
    ),
    "a list gives another street": (
        lambda d: d.office.application(**ELM),
        lambda d: d.office.values({"street": "9 Oak Rd"}),
        "statement_of_values-",
    ),
    "an application gives another street": (
        lambda d: d.office.values({"street": "9 Oak Rd"}),
        lambda d: d.office.application(**ELM),
        "application-",
    ),
    "a loss run has another carrier": (
        lambda d: d.office.application(**CARRIER),
        lambda d: loss_run(d, carrier="Summit Indemnity"),
        "The current carrier differs: ",
    ),
    "an application has another carrier": (
        lambda d: loss_run(d, carrier="Summit Indemnity"),
        lambda d: d.office.application(**CARRIER),
        "The current carrier differs: ",
    ),
    "a loss run has another name": (
        lambda d: d.office.application(insured__legal_name=ALDER),
        lambda d: loss_run(d, insured_name="Alder Works LLC"),
        "The named insured differs: ",
    ),
    "an application has another name": (
        lambda d: loss_run(d, insured_name="Alder Works LLC"),
        lambda d: d.office.application(insured__legal_name=ALDER),
        "The named insured differs: ",
    ),
}


@pytest.mark.parametrize("order", LATER)
def test_nothing_that_comes_after_the_hand_off_is_settled_by_it(
    desk: Desk, every_cell: None, order: str
) -> None:
    before, after, words = LATER[order]
    with desk.later(0):
        uploads(desk, before(desk))
    with desk.later():
        desk.hands_off()
        assert of_papers(desk) == []
    with desk.later():
        uploads(desk, after(desk))
        assert [(w[: len(words)], over) for w, over in of_papers(desk)] == [(words, False)]


@pytest.mark.parametrize("about", ["a premises", "a name"])
def test_a_paper_that_agrees_opens_nothing_again_after_the_hand_off(
    desk: Desk, every_cell: None, about: str
) -> None:
    """The time is that of the papers that disagree, not of each one that names the value."""
    first, second, _ = LATER[
        "a list names a new premises" if about == "a premises" else "a loss run has another name"
    ]
    with desk.later(0):
        uploads(desk, first(desk))
        uploads(desk, second(desk))
    with desk.later():
        ((_, over),) = of_papers(desk)
        assert not over
        desk.hands_off()
    with desk.later():
        uploads(desk, second(desk) if about == "a premises" else first(desk))
        assert {over for _, over in of_papers(desk)} == {True}


def test_a_second_loss_run_with_the_same_name_and_fault_is_open(papers: Desk) -> None:
    """The words of its note are those the hand-off has settled. Its paper is another one."""
    desk, name = papers, "loss_run.xlsx"

    def arrives(year: int) -> None:
        run = _periods(desk.office, year, line="")
        desk.office.read[name] = desk.office.read[run[0]]
        uploads(desk, (name, *run[1:]))

    with desk.later(0):
        arrives(2023)
    with desk.later():
        before = warned(desk)
        assert {over for _, over in before} == {False}
        desk.hands_off()
        assert {over for _, over in warned(desk)} == {True}
    with desk.later():
        arrives(2024)
        fresh = [words for words, over in warned(desk) if not over]
        assert len(fresh) == 1 and fresh[0].startswith(f"{name}: ")
        assert fresh[0] in dict(before)


def test_a_sentence_from_before_is_settled_though_its_dates_are_read_in_words(desk: Desk) -> None:
    """It has neither a time nor the values it is about: the log of the hand-off knows it again
    by the words it is stored with, and not by those a person reads."""
    about = "The effective date differs: old.pdf says {}; the broker's email says {}"
    old = {
        "code": "effective_date_differs",
        "severity": "error",
        "message": f"Across documents: {about.format('2027-02-10', '2027-03-10')}",
        "fields": ["submission.effective_date"],
    }
    read = about.format("Feb 10, 2027", "Mar 10, 2027")
    with desk.later():
        desk.file.attention = [old, *desk.file.attention]
        desk.book.db.commit()
        assert read in [words.removeprefix("Across documents: ") for words in above(desk)]
        desk.hands_off()
        entry = str(logged(desk))
        assert not [word for word in ("old.pdf", "2027-02-10", "Feb 10") if word in entry]
        ((words, over),) = of_papers(desk)
        assert read in words and over
