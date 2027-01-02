"""A paper that says something else than the file holds: one line for each paper, on the file
and in every count, until a person has looked at each value."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from app import rows
from app.clearance.wording import date_words
from app.enums import DocumentType, Stage
from app.intake import notes
from app.models import Document, ExtractionRun, Fact, InboundEmail, Submission
from sqlalchemy import delete, event, select, update
from test_after_a_deletion import ALDER, File, Office
from test_after_a_deletion import every_cell as every_cell
from test_after_a_deletion import office as office
from test_after_a_hand_off import Desk as HandedOff
from test_agent_bounds import context, every_page, run_row
from test_ingestion import key as key
from test_limited_reader import through_gateway
from test_needs_you import Book
from test_needs_you import book as book
from test_requests_that_end import Desk, waits
from test_requests_that_end import desk as desk
from test_settled_by_a_hand_off import raises_a_flag

Row = dict[str, Any]
TAX, OTHER_TAX = "00-7310001", "00-7310002"
SAID = {
    "insured__legal_name": ALDER,
    "insured__tax_id": TAX,
    "submission__lines": "Property",
    "submission__effective_date": "2027-02-01",
}


@pytest.fixture
def mine(desk: Desk, book: Book) -> Desk:
    """A file of Priya's with an application that gives every value of `SAID`."""
    desk.opens(desk.office.application(**SAID), lines=("property",))
    book.post(desk.file, "assign", underwriter_id=str(book.uw.id))
    desk.office.headers = book.reader
    return desk


def lines(desk: Desk) -> list[str]:
    """The card's lines, which are the file's notes too."""
    page = desk.page()
    said = [note["message"] for note in page["conflicts"]]
    assert said == [note["message"] for note in page["attention"] if note["message"] in said]
    return said


def value(desk: Desk, field: str) -> Row:
    """A value as the review page has it, with how many wait there for a person: all but the
    first named insured's name and relation, which code works out from the insured's name."""
    page = desk.page("/facts")
    (found,) = [f for f in page["facts"] if f["field"] == field]
    ours = [f for f in page["facts"] if f["subject_type"] == "named_insured" and f["flags"]]
    return {**found, "waiting": page["needs_attention"] - len(ours)}


def confirms_all(desk: Desk) -> None:
    """The page's button for all: it sends the values without a flag."""
    facts = desk.page("/facts")["facts"]
    clean = [f["id"] for f in facts if not f["flags"] and f["evidence"] == "verified"]
    desk.post("facts/confirm", fact_ids=clean)


def named_as(desk: Desk | HandedOff, name: str, **said: str) -> File:
    """An application under this name, which another paper of the file can have too. All rows
    of a test have one time, so those with this name go back, and this paper is the later one.
    By a microsecond only: an hour would show, and a page that gives the time of the upload
    instead of the day the email came would pass."""
    desk.office.db.execute(
        update(Document)
        .where(Document.filename == name)
        .values(created_at=Document.created_at - timedelta(microseconds=1))
    )
    paper = desk.office.application(**said)
    desk.office.read[name] = desk.office.read[paper[0]]
    return (name, *paper[1:])


def test_a_paper_has_one_line_with_the_values_that_decide_something_first(mine: Desk) -> None:
    office = mine.office
    revised = office.application(
        insured__year_established="1990",
        insured__employees="80",
        insured__tax_id=OTHER_TAX,
        insured__legal_name=f"{ALDER} Holdings",
        submission__lines="General Liability, Property",
        submission__effective_date="2027-03-01",
    )
    mine.adds(office.application(insured__year_established="1985", insured__employees="60"))
    assert lines(mine) == []
    mine.adds(revised)
    name = revised[0]
    assert lines(mine) == [
        f"{name} differs from the file in 6 values: effective date, lines requested, "
        "legal name and 3 more"
    ]
    # What is stored reads well too, for a program without this rule.
    stored = [n["message"] for n in mine.file.attention if n.get("paper")]
    assert stored == [f"{name} differs from the file"]
    assert value(mine, "lines")["flags"] == [
        f"The application ({name}) says General liability, Property"
    ]


def test_a_name_that_two_records_share_stands_where_the_insureds_own_does(mine: Desk) -> None:
    office = mine.office

    def listed(tax: str) -> File:
        first = {"name": ALDER, "relation": "first_named", "tax_id": tax}
        return office.table("named_insured_schedule", first)

    mine.adds(office.application(insured__annual_revenue="1000000"), listed(TAX))
    # One paper with both: an application can hold a schedule of its own.
    both = {"named_insureds[0].name": ALDER, "named_insureds[0].relation": "first_named",
            "named_insureds[0].tax_id": OTHER_TAX}  # fmt: skip
    revised = office.application(
        insured__annual_revenue="2000000", insured__tax_id=OTHER_TAX, **both
    )
    mine.adds(revised)
    assert lines(mine) == [
        f"{revised[0]} differs from the file in 3 values: federal tax ID (2) and annual revenue"
    ]


def test_a_revised_list_of_buildings_counts_a_name_once(desk: Desk) -> None:
    def listed(worth: int, built: int, stories: int) -> File:
        return desk.office.values(
            *(
                {
                    "building_number": n,
                    "building_value": worth + n,
                    "year_built": built if n < 5 else 1990,
                    "contents_value": worth if n < 4 else 9000,
                    "stories": stories if n < 3 else 1,
                }
                for n in range(1, 13)
            )
        )

    desk.opens(listed(400000, 1970, 1), lines=("property",))
    revised = listed(500000, 1980, 2)
    desk.adds(revised)
    assert lines(desk) == [
        f"{revised[0]} differs from the file in 21 values: building value (12), year built (4), "
        "contents value (3) and 2 more"
    ]


def test_each_value_leaves_the_line_and_the_last_takes_it(mine: Desk, book: Book) -> None:
    """The file, the list, the brief and the manager's column say the same after each step."""
    revised = mine.office.application(
        **SAID | {"insured__tax_id": OTHER_TAX, "submission__effective_date": "2027-03-01"}
    )
    mine.adds(revised)

    def says(*names: str) -> None:
        words = f"{revised[0]} differs from the file in "
        words += f"{len(names)} values: " if len(names) > 1 else "1 value: "
        expected = [words + " and ".join(names)] if names else []
        assert lines(mine) == expected
        assert waits(mine, book) == len(expected)
        assert expected == [] or book.row(mine.file)["text"] == expected[0]
        assert value(mine, "tax_id")["waiting"] == len(names)

    says("effective date", "federal tax ID")
    mine.office.confirms(mine.file, "tax_id")
    says("effective date")
    # A later paper that repeats what the file holds settles nothing.
    mine.adds(mine.office.application(**SAID))
    says("effective date")
    mine.office.corrects(mine.file, "effective_date", "2027-02-15")
    says()


@pytest.mark.parametrize("decided", ["confirms", "corrects"])
def test_a_later_paper_brings_a_value_back_that_a_person_had_settled(
    mine: Desk, book: Book, decided: str
) -> None:
    office = mine.office
    if decided == "confirms":
        office.confirms(mine.file, "tax_id")
    else:
        office.corrects(mine.file, "tax_id", "00-7310009")
    held = value(mine, "tax_id")
    assert (held["contradicted"], held["waiting"]) == (False, 0)
    again = office.client.post(f"/api/facts/{held['id']}/confirm", headers=office.headers)
    assert again.status_code == 409

    mine.adds(office.application(insured__tax_id=OTHER_TAX))
    came = value(mine, "tax_id")
    assert (came["contradicted"], came["waiting"], waits(mine, book)) == (True, 1, 1)
    assert came["value"] == held["value"]
    office.confirms(mine.file, "tax_id")
    kept = value(mine, "tax_id")
    assert {k: kept[k] for k in ("value", "status", "original_value", "override_reason")} == {
        k: held[k] for k in ("value", "status", "original_value", "override_reason")
    }
    assert (kept["contradicted"], kept["waiting"], waits(mine, book)) == (False, 0, 0)
    assert "Confirmed Federal tax ID" in mine.log()


def test_a_word_given_while_the_reading_waits_for_the_file_settles_nothing(
    mine: Desk, book: Book
) -> None:
    """The reading is over, and a person's click still holds the file: they have not seen it."""
    word = {"status": "confirmed", "reviewed_by_user_id": book.uw.id}

    def clicked(mapper: Any, connection: Any, run: ExtractionRun) -> None:
        mark = update(Fact).where(Fact.submission_id == mine.file.id, Fact.field == "tax_id")
        connection.execute(mark.values(**word, reviewed_at=datetime.now(UTC)))

    event.listen(ExtractionRun, "before_insert", clicked)
    try:
        mine.adds(mine.office.application(insured__tax_id=OTHER_TAX))
    finally:
        event.remove(ExtractionRun, "before_insert", clicked)
    came = value(mine, "tax_id")
    assert (came["status"], came["contradicted"], len(lines(mine))) == ("confirmed", True, 1)


def test_a_value_confirmed_while_the_paper_is_read_is_not_settled(
    mine: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    office, read = mine.office, mine.office.structured

    def slow(*, task: str, **asked: Any) -> Any:
        if task not in ("email.read", "document.classify", "judge.critical"):
            office.confirms(mine.file, "tax_id")
        return read(task=task, **asked)

    monkeypatch.setattr(office, "structured", slow)
    mine.adds(office.application(insured__tax_id=OTHER_TAX))
    came = value(mine, "tax_id")
    assert (came["status"], came["contradicted"]) == ("confirmed", True)
    assert len(lines(mine)) == 1


def test_another_spelling_or_form_of_a_number_is_the_same_value(mine: Desk) -> None:
    mine.adds(mine.office.application(insured__annual_revenue="$1,250,000.00"))
    mine.office.confirms(mine.file, "annual_revenue")
    mine.adds(
        mine.office.application(
            insured__legal_name=f"  {ALDER.upper()} ",
            insured__annual_revenue="1.25M",
            submission__effective_date="February 1, 2027",
        )
    )
    assert lines(mine) == []
    mine.adds(mine.office.application(insured__annual_revenue="1,300,000"))
    (line,) = lines(mine)
    assert line.endswith("differs from the file in 1 value: annual revenue")


def test_when_the_paper_a_value_came_from_goes_the_line_says_what_is_left(mine: Desk) -> None:
    """The deletion writes the value anew, from the oldest paper that still gives it."""
    office = mine.office
    mine.adds(office.application(insured__employees="60", insured__tax_id=TAX))
    first = mine.adds(office.application(insured__year_established="1985", insured__dba="Elm"))
    second = office.application(
        insured__year_established="1990",
        insured__employees="75",
        insured__dba="Oak Works",
        submission__effective_date="2027-03-01",
    )
    mine.adds(second)
    third = office.application(insured__year_established="1995", insured__dba="OAK WORKS")
    last = mine.adds(third)
    assert lines(mine) == [
        f"{second[0]} differs from the file in 4 values: effective date, "
        "year established, employees and 1 more",
        f"{third[0]} differs from the file in 2 values: year established and doing business as",
    ]
    office.deletes(first)
    assert value(mine, "year_established")["value"] == 1990
    assert lines(mine) == [
        f"{second[0]} differs from the file in 2 values: effective date and employees",
        f"{third[0]} differs from the file in 1 value: year established",
    ]
    office.deletes(last)
    assert lines(mine) == [
        f"{second[0]} differs from the file in 2 values: effective date and employees"
    ]


def test_a_deletion_leaves_what_a_paper_says_of_another_premises(desk: Desk) -> None:
    """Only the records the deleted paper named are compared again."""
    office = desk.office

    def listed(**buildings: Row) -> File:
        return office.values(*({"location_number": int(n[1:])} | b for n, b in buildings.items()))

    desk.opens(
        listed(b1={"building_value": 400000}, b2={"building_value": 400000}), lines=("property",)
    )
    first = desk.adds(listed(b1={"year_built": 1970}))
    second = listed(
        b1={"building_value": 450000, "year_built": 1980}, b2={"building_value": 450000}
    )
    desk.adds(second)
    words = f"{second[0]} differs from the file in"
    assert lines(desk) == [f"{words} 3 values: building value (2) and year built"]
    office.deletes(first)
    assert lines(desk) == [f"{words} 2 values: building value (2)"]


def test_a_deleted_paper_takes_no_remark_of_another_one_with_its_name(mine: Desk) -> None:
    """A remark names its paper by name alone. Without it the value would pass for verified,
    and the button for all would settle a line that nobody has looked at."""
    office = mine.office
    mine.adds(named_as(mine, "scan.xlsx", insured__tax_id=OTHER_TAX))
    remark = value(mine, "tax_id")["flags"]
    assert remark == [f"The application (scan.xlsx) says {OTHER_TAX}"]
    office.deletes(mine.adds(named_as(mine, "scan.xlsx", insured__employees="60")))
    assert value(mine, "tax_id")["flags"] == remark
    confirms_all(mine)
    assert lines(mine) == ["scan.xlsx differs from the file in 1 value: federal tax ID"]


def test_a_paper_that_agrees_since_a_deletion_hides_no_sentence(desk: Desk) -> None:
    """Its line has nothing left to say of the carrier, so the sentence is what the value's
    remark says, and the button for all leaves the value out."""
    office = desk.office
    desk.opens(office.values({"building_value": 400000}), lines=("property",))
    first = desk.adds(office.application(submission__prior_carrier="Copperline Casualty"))
    second = office.application(submission__prior_carrier="Harrow Mutual")
    desk.adds(second, loss_run(desk, carrier="Summit Indemnity"))
    office.deletes(first)
    (note,) = lines(desk)
    assert note.startswith(f"The current carrier differs: {second[0]} says Harrow Mutual; ")
    assert value(desk, "prior_carrier")["flags"] == [f"Across documents: {note}"]
    confirms_all(desk)
    assert lines(desk) == [note]


def test_a_settled_line_hides_no_later_sentence(mine: Desk) -> None:
    office = mine.office
    mine.adds(office.application(insured__legal_name="Alder Works LLC"))
    office.confirms(mine.file, "legal_name")
    mine.adds(loss_run(mine, insured_name="Alder Group LLC"))
    (note,) = lines(mine)
    came = value(mine, "legal_name")
    assert came["contradicted"] and came["flags"][-1] == f"Across documents: {note}"


def test_a_value_that_is_gone_is_not_settled(mine: Desk) -> None:
    """No way through the app takes a value and leaves the paper that disagrees with it. If one
    comes, the line must not go in silence."""
    mine.adds(mine.office.application(insured__tax_id=OTHER_TAX))
    (line,) = lines(mine)
    mine.office.db.execute(delete(Fact).where(Fact.field == "tax_id"))
    mine.office.db.commit()
    assert lines(mine) == [line]


def test_a_correction_that_outlives_its_paper_stays_settled(mine: Desk) -> None:
    office = mine.office
    first = mine.adds(office.application(insured__year_established="1985"))
    mine.adds(office.application(insured__year_established="1990"))
    assert len(lines(mine)) == 1
    office.corrects(mine.file, "year_established", 1987)
    assert lines(mine) == []
    office.deletes(first)
    assert (value(mine, "year_established")["value"], lines(mine)) == (1987, [])


@pytest.mark.parametrize("kind", ["locations", "buildings"])
def test_a_removed_record_leaves_the_line_and_comes_back_with_it(
    desk: Desk, book: Book, kind: str
) -> None:
    office, elm = desk.office, {"street": "12 Elm St"}
    desk.opens(office.values(elm | {"building_value": 400000}), lines=("property",))
    desk.adds(office.values(elm | {"building_value": 450000}))
    (line,) = lines(desk)
    building = office.buildings(desk.file)[1, 1]
    row = building if kind == "buildings" else building.location
    rows.remove(office.db, desk.file, kind, row, book.uw, "Sold")
    assert lines(desk) == []
    rows.restore(office.db, desk.file, kind, row, book.uw)
    assert lines(desk) == [line]


def loss_run(desk: Desk | HandedOff, **said: str) -> File:
    """One for the current year, by line, with these words at its head."""
    given = {
        "loss_periods[0].line": "property",
        "loss_periods[0].period_start": "2026-02-01",
        "loss_periods[0].period_end": "2027-02-01",
        **{f"loss_run.{name}": words for name, words in said.items()},
    }
    cells = [{"field": p, "sheet": "Sheet", "cell": f"B{row}"} for row, p in enumerate(given, 1)]
    return desk.office._file("loss_run", list(given.items()), {"cells": cells})


@pytest.mark.parametrize("about", ["name", "date", "carrier"])
def test_a_sentence_ends_with_a_word_on_its_value(desk: Desk, book: Book, about: str) -> None:
    """A loss run's name and carrier, and the email's date, stand on no value of the file, so
    a sentence says that they differ. A paper that agrees does not bring it back."""
    office = desk.office
    agrees = {"insured_name": ALDER, "carrier": "Copperline Casualty"}
    differs, field, words = {
        "name": ({"insured_name": "Alder Works LLC"}, "legal_name", "The named insured"),
        "date": ({}, "effective_date", "The effective date"),
        "carrier": ({"carrier": "Harrow Mutual"}, "prior_carrier", "The current carrier"),
    }[about]
    desk.file = office.opens(
        office.application(**SAID, submission__prior_carrier="Copperline Casualty"),
        loss_run(desk, **agrees | differs),
        name=ALDER,
        effective="2027-03-01" if about == "date" else "2027-02-01",
    )
    book.post(desk.file, "assign", underwriter_id=str(book.uw.id))
    office.headers = book.reader
    (note,) = lines(desk)
    assert note.startswith(f"{words} differs: ") and waits(desk, book) == 1
    office.confirms(desk.file, field)
    assert (lines(desk), waits(desk, book)) == ([], 0)
    desk.adds(loss_run(desk, **agrees))
    assert (lines(desk), waits(desk, book)) == ([], 0)
    if about == "name":
        desk.adds(loss_run(desk, **agrees | differs))
        assert (len(lines(desk)), waits(desk, book)) == (1, 1)
        assert value(desk, field)["contradicted"]


def test_a_person_reads_dates_in_words_and_an_agent_what_is_stored(desk: Desk, book: Book) -> None:
    """On the file and in the list. What an agent is given stays word for word as it was: the
    dates, and a remark without the time its paper was received. A paper's name stays too."""
    office, db, scan = desk.office, desk.office.db, "2026-11-30 scan.xlsx"
    desk.file = office.opens(named_as(desk, scan, **SAID), effective="2027-03-01")
    desk.adds(named_as(desk, scan, insured__tax_id=OTHER_TAX))
    book.post(desk.file, "assign", underwriter_id=str(book.uw.id))
    office.headers = book.reader
    about, mail = f"The effective date differs: {scan} says ", "; the broker's email says "
    note = f"{about}Feb 1, 2027{mail}Mar 1, 2027"
    assert [line for line in lines(desk) if line.startswith(about)] == [note]
    office.confirms(desk.file, "tax_id")
    assert book.row(desk.file)["text"] == note

    stored = f"{about}2027-02-01{mail}2027-03-01"
    ctx = context(db, run_row(db, desk.file, book.uw))
    for tool, part in (("get_conflicts", "conflicts"), ("get_standing", "attention")):
        answer = "\n".join(every_page(ctx, tool))
        assert part in answer and stored in answer and "Feb 1" not in answer
    answer = "\n".join(every_page(ctx, "get_facts", {"topic": "insured"}))
    assert f"The application ({scan}) says {OTHER_TAX}" in answer
    assert f"Across documents: {stored}" in office.fact(desk.file, "effective_date").flags
    assert notes.on_screen(no_day := f"{about}2027-02-30") == no_day


def test_an_application_that_prints_none_still_differs_from_the_loss_run(desk: Desk) -> None:
    """A sentence names a value and says nothing of its own of it: that is not the word "None"."""
    office = desk.office
    desk.opens(
        office.application(**SAID, submission__prior_carrier="None"),
        loss_run(desk, carrier="Summit Indemnity"),
        lines=("property",),
    )
    (note,) = lines(desk)
    assert note.startswith("The current carrier differs: ") and " says None; " in note
    office.confirms(desk.file, "prior_carrier")
    assert lines(desk) == []


def test_no_sentence_says_what_a_line_says(mine: Desk, book: Book) -> None:
    renamed = mine.office.application(insured__legal_name="Alder Works LLC")
    email = mine.adds(renamed)
    assert lines(mine) == [f"{renamed[0]} differs from the file in 1 value: legal name"]
    assert waits(mine, book) == 1
    flags = value(mine, "legal_name")["flags"]
    assert flags == [f"The application ({renamed[0]}) says Alder Works LLC"]
    mine.office.deletes(email)
    assert (lines(mine), value(mine, "legal_name")["flags"]) == ([], [])


ELM = {"locations[0].number": "1", "locations[0].street": "12 Elm St"}


@pytest.fixture
def two_lists(desk: Desk, book: Book) -> Desk:
    """An application with one premises and a list of values with two."""
    desk.opens(
        desk.office.application(**SAID, **ELM),
        desk.office.values(
            {"street": "12 Elm St", "building_value": 400000},
            {"location_number": 3, "street": "9 Oak Rd", "building_value": 300000},
        ),
        lines=("property",),
    )
    book.post(desk.file, "assign", underwriter_id=str(book.uw.id))
    desk.office.headers = book.reader
    return desk


def oak(desk: Desk) -> Row:
    page = desk.page("/facts")
    (street,) = [f for f in page["facts"] if f["value"] == "9 Oak Rd"]
    return street  # type: ignore[no-any-return]


def test_a_premises_only_one_paper_lists_waits_for_its_street(two_lists: Desk, book: Book) -> None:
    desk = two_lists
    (note,) = lines(desk)
    assert note.startswith("Premises 3 is on statement_of_values-") and " but not on app" in note
    assert note.endswith("Confirm or correct its street, or remove it under Property exposures.")
    street = oak(desk)
    assert [f.removeprefix("Across documents: ") for f in street["flags"]] == [note]
    confirms_all(desk)
    assert (lines(desk), waits(desk, book)) == ([note], 1)
    done = desk.office.client.post(
        f"/api/facts/{street['id']}/confirm", headers=desk.office.headers
    )
    assert done.status_code == 200
    assert (lines(desk), waits(desk, book)) == ([], 0)


def test_a_confirmed_premises_stays_settled_when_a_later_list_repeats_it(two_lists: Desk) -> None:
    desk, again = two_lists, {"location_number": 3, "building_value": 300000}
    desk.office.client.post(f"/api/facts/{oak(desk)['id']}/confirm", headers=desk.office.headers)
    desk.adds(desk.office.values(again | {"street": "9 Oak Rd"}))
    assert lines(desk) == []
    other = desk.office.values(again | {"street": "11 Oak Rd"})
    desk.adds(other)
    assert lines(desk) == [f"{other[0]} differs from the file in 1 value: street"]


def test_a_premises_only_one_paper_lists_ends_when_it_is_removed(two_lists: Desk) -> None:
    (note,) = lines(two_lists)
    row = oak(two_lists)["subject_id"]
    two_lists.post(f"rows/locations/{row}/remove", reason="Not theirs")
    assert lines(two_lists) == []
    two_lists.post(f"rows/locations/{row}/restore")
    assert lines(two_lists) == [note]


def test_a_premises_without_a_street_waits_for_its_address(desk: Desk) -> None:
    desk.opens(
        desk.office.application(**SAID, **ELM),
        desk.office.values({"location_number": 3, "city": "Dayton", "building_value": 300000}),
        lines=("property",),
    )
    (note,) = lines(desk)
    assert "Confirm or correct its address, or remove it" in note
    desk.office.confirms(desk.file, "city")
    assert lines(desk) == []


@pytest.mark.parametrize("days", [0, 1])
def test_two_papers_with_one_name_say_when_they_were_received(mine: Desk, days: int) -> None:
    """In the line, in the list of papers and on the review page: the day, and the time where
    the day is the same too."""
    office, name = mine.office, "application.xlsx"

    def adds(tax: str) -> InboundEmail:
        paper = named_as(mine, name, insured__tax_id=tax)
        return office.db.get_one(InboundEmail, mine.adds(paper))

    first = adds(OTHER_TAX)
    differs = "differs from the file in 1 value: federal tax ID"
    assert lines(mine) == [f"{name} {differs}"]
    first.received_at -= timedelta(days=days)
    office.db.commit()
    second = adds("00-7310003")
    words = []
    for email in (first, second):
        at = email.received_at.astimezone(ZoneInfo("America/New_York"))
        clock = f", {at.hour % 12 or 12}:{at:%M %p}" if days == 0 else ""
        words.append(f"received {date_words(at.date())}{clock}")
    assert lines(mine) == [f"{name} ({when}) {differs}" for when in words]
    remarks = zip(words, (OTHER_TAX, "00-7310003"), strict=True)
    assert value(mine, "tax_id")["flags"] == [
        f"The application ({name}, {when}) says {tax}" for when, tax in remarks
    ]
    papers: Any = mine.page("/documents")
    assert {d["received"] for d in papers if d["filename"] == name} == set(words)
    assert {d["received"] for d in papers if d["filename"] != name} == {None}


def test_a_remark_says_which_of_two_papers_with_one_name_it_means(mine: Desk) -> None:
    """At the value, where the name alone would be that of its own source too."""
    name = "application.xlsx"

    def adds(dba: str) -> str:
        email = mine.adds(named_as(mine, name, insured__dba=dba))
        papers: Any = mine.page("/documents")
        return str(next(d for d in papers if d["inbound_email_id"] == str(email))["id"])

    def remarks() -> list[str]:
        return value(mine, "dba")["flags"]  # type: ignore[no-any-return]

    def says(paper: str, dba: str) -> str:
        papers: Any = mine.page("/documents")
        (when,) = [d["received"] for d in papers if d["id"] == paper]
        assert when.startswith("received ")
        return f"The application ({name}, {when}) says {dba}"

    adds("Elm Works")
    second = adds("Oak Works")
    assert remarks() == [says(second, "Oak Works")]
    # What is stored names no time: a deletion finds the remark by the name.
    stored = f"The application ({name}) says Oak Works"
    assert mine.office.fact(mine.file, "dba").flags == [stored]
    # A remark from before there were notes: the other paper of the two.
    kept = mine.file.attention
    mine.file.attention = []
    mine.office.db.commit()
    assert remarks() == [says(second, "Oak Works")]
    mine.file.attention = kept
    mine.office.db.commit()
    third = adds("Oak Works")
    assert remarks() == [says(second, "Oak Works"), says(third, "Oak Works")]
    # Of three, and without a note, nobody can tell.
    mine.file.attention = []
    mine.office.db.commit()
    assert remarks() == [stored]


def test_reading_an_email_again_does_not_bring_a_settled_value_back(mine: Desk) -> None:
    office = mine.office
    email = mine.adds(office.application(insured__tax_id=OTHER_TAX))
    papers: Any = mine.page("/documents")
    (paper,) = [d for d in papers if d["inbound_email_id"] == str(email)]
    assert len(lines(mine)) == 1
    office.confirms(mine.file, "tax_id")
    assert lines(mine) == []
    for path in (f"documents/{paper['id']}/extract", f"intake/emails/{email}/retry"):
        office.client.post(f"/api/{path}", headers=office.headers)
        assert lines(mine) == []


def test_a_note_written_before_papers_were_compared_stays_as_it_was(mine: Desk) -> None:
    """A file that exists already: its note names no value, so nothing can settle it. The next
    paper writes it anew."""
    office = mine.office
    mine.adds(loss_run(mine, insured_name="Alder Works LLC"))
    (note,) = mine.file.attention
    old = {k: note[k] for k in ("code", "severity", "message", "fields")}
    mine.file.attention = [old]
    office.db.commit()
    office.confirms(mine.file, "legal_name")
    assert lines(mine) == [old["message"]]
    mine.adds(office.application(insured__employees="60"))
    assert lines(mine) == []


def test_two_files_of_one_insured_are_settled_apart(mine: Desk, book: Book) -> None:
    """A broker of record letter opens a second file for the insured of the first."""
    office, first = mine.office, mine.file
    mine.adds(office.application(insured__tax_id=OTHER_TAX))
    mine.opens(office.application(**SAID), lines=("property",))
    book.post(mine.file, "assign", underwriter_id=str(book.uw.id))
    own = Fact.submission_id == mine.file.id, Fact.subject_type == "insured"
    office.db.execute(update(Fact).where(*own).values(subject_id=first.insured_id))
    mine.file.insured_id = first.insured_id
    office.db.commit()
    mine.adds(office.application(insured__tax_id=OTHER_TAX))
    assert (book.entry(first)["attention"], waits(mine, book)) == (1, 1)
    office.confirms(mine.file, "tax_id")
    assert (book.entry(first)["attention"], waits(mine, book)) == (1, 0)


@pytest.mark.parametrize("own_files_only", [False, True])
def test_beside_an_open_flag_the_line_is_said_once_and_is_what_they_can_do(
    book: Book, office: Office, monkeypatch: pytest.MonkeyPatch, own_files_only: bool
) -> None:
    """In an installed copy a flag about a file they may not open waits for somebody else. The
    paper's line is theirs all the same, so the file still calls them."""
    desk = HandedOff(book, office, book.assign(41))
    desk.file.effective_date = desk.day + timedelta(days=40)
    with desk.later(0):
        raises_a_flag(desk)
    with desk.later():
        office.headers = book.manager
        paper = office.application(insured__tax_id=OTHER_TAX)
        office.adds(desk.file, paper)
        book.sees(desk.file)
        if own_files_only:
            book.reader = through_gateway(book.client, monkeypatch, book.db, book.uw)
        row = book.row(desk.file)
        line = f"{paper[0]} differs from the file in 1 value: federal tax ID"
        if own_files_only:
            assert (row["title"], row["text"]) == ("1 item needs attention", line)
            assert row["also"] == ["waiting on a clearance decision"]
        else:
            assert row["title"] == "1 clearance flag to decide"
            assert row["also"] == ["1 item needs attention"]
        assert row["group"] == "needs_you"


@pytest.mark.parametrize("own_files_only", [False, True])
@pytest.mark.parametrize("stage", [Stage.IN_REVIEW, Stage.READY_FOR_RATING])
def test_twenty_files_with_a_line_ask_the_database_as_often_as_one(
    book: Book, monkeypatch: pytest.MonkeyPatch, own_files_only: bool, stage: Stage
) -> None:
    """Two papers of each file differ from it and share their name."""
    db, counts, statements = book.db, list[int](), list[str]()
    files = list(db.scalars(select(Submission).order_by(Submission.reference).limit(20)))
    for file in files:
        file.stage, file.assigned_underwriter_id = stage, None
        for number in range(2):
            paper = Document(
                organisation_id=book.org.id, submission_id=file.id, filename="application.pdf",
                type=DocumentType.APPLICATION, content_type="application/pdf", size_bytes=1,
                sha256=str(number), storage_key=f"{file.id}/{number}",
            )  # fmt: skip
            db.add(paper)
            db.flush()
            says = [
                notes.value_of("submission", file.id, "effective_date", "1999-01-01"),
                notes.value_of("insured", file.insured_id, "tax_id", OTHER_TAX),
            ]
            notes.add_paper(file, paper, datetime.now(UTC) + timedelta(days=400), says)
    db.flush()
    if own_files_only:
        book.reader = through_gateway(book.client, monkeypatch, db, book.uw)

    def note(conn: Any, cursor: Any, statement: str, *_: Any) -> None:
        statements.append(statement)

    connection = db.connection()
    event.listen(connection, "before_cursor_execute", note)
    try:
        for some in (files[:1], files[:5], files):
            for file in some:
                file.assigned_underwriter_id = book.uw.id
            db.flush()
            db.expire_all()
            statements.clear()
            listed = {f["id"]: f for f in book.queue()["files"]}
            counts.append(len(statements))
    finally:
        event.remove(connection, "before_cursor_execute", note)
    for file in files:
        row = listed[str(file.id)]
        asks = [words for words in [row["title"], *row["also"]] if "attention" in words]
        assert asks == (["2 items need attention"] if stage == Stage.IN_REVIEW else [])
    assert len(set(counts)) == 1, counts
