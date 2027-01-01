"""What stands above the hand-off button, what the click settles of it, and what the log and
the file say of it afterwards (depth contract 15, F3)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from app import facts, listeners
from app.clearance import engine
from app.clearance.wording import date_words
from app.decisions import record_basis
from app.enums import ConfigKind, DecisionKind, EvaluationTrigger, Stage, VersionStatus
from app.followups.job import follow_up_job
from app.handoff import endorsements
from app.handoff import settled as settled_by
from app.intake import notes
from app.models import ConfigVersion, Endorsement, Fact, Location, Submission
from app.workflow.moves import move_stage
from sqlalchemy import select
from test_after_a_deletion import Office
from test_after_a_deletion import every_cell as every_cell
from test_after_a_deletion import office as office
from test_after_a_hand_off import RESTS, STATE, Desk, States, restricted
from test_after_a_hand_off import asked_behind_a_gateway_too as asked_behind_a_gateway_too
from test_after_a_hand_off import desk as desk
from test_after_a_hand_off import states as states
from test_ai_check import ai as ai
from test_drafts import _periods
from test_limited_reader import seeded, through_gateway
from test_needs_you import Book, request_items
from test_needs_you import book as book
from test_needs_you import flagged as flagged
from test_needs_you import words as in_the_list
from uw_synth.inputs import ENDORSEMENT_RULES

Row = dict[str, Any]


def asked(desk: Desk, path: str = "") -> tuple[Row, Row]:
    """The answer to its underwriter here, and behind the sign-in of an installed copy, where
    they are given no email that somebody else uploaded."""

    def ask() -> Row:
        done = desk.book.client.get(
            f"/api/submissions/{desk.file.id}{path}", headers=desk.book.reader
        )
        assert done.status_code == 200, done.text
        found: Row = done.json()
        return found

    return ask(), restricted(desk.book.db, desk.book.uw, ask)


def page(desk: Desk) -> Row:
    here, installed = asked(desk, "/handoff")

    def said(answer: Row) -> Row:
        """Of a flag only that it is there: its words may name another file here alone."""
        lines = [w if w["code"] != "clearance_flag" else w["code"] for w in answer["warnings"]]
        return answer | {"warnings": lines}

    assert said(installed) == said(here)
    return here


def on_file(desk: Desk) -> Row:
    here, installed = asked(desk)
    for part in ("attention", "conflicts"):
        assert installed[part] == here[part]
    return here


def warned(desk: Desk) -> list[tuple[str, bool]]:
    """What the file's own pages say of its papers and values, each with whether it is settled."""
    return [(n["message"], bool(n.get("settled"))) for n in on_file(desk)["attention"]]


def settled(desk: Desk, text: str) -> tuple[str, bool]:
    return f"{text} · settled by the hand-off on {date_words(desk.day)}", True


def above(desk: Desk) -> list[str]:
    """Each line above the button, as it reads there."""
    lines = []
    for line in page(desk)["warnings"]:
        value = f"{line['label']}: {line['was']}, now {line['now']}. " if line["label"] else ""
        lines.append(value + line["text"])
    return lines


def logged(desk: Desk) -> Row:
    desk.office.headers = desk.book.reader
    return next(e for e in desk.office.log(desk.file) if e["action"] == "handoff.handed_off")


@pytest.fixture
def papers(book: Book, office: Office, every_cell: None) -> Desk:
    """A file of several lines, with a loss run that does not say them."""
    desk = Desk(book, office, book.assign(61))
    with desk.later(0):
        combined_run(desk, 2022)
    return desk


def combined_run(desk: Desk, year: int) -> None:
    desk.office.headers = desk.book.sign_in("constance")
    desk.office.adds(desk.file, _periods(desk.office, year, line=""))
    desk.book.db.refresh(desk.file)


def loss_run(desk: Desk) -> str:
    [note] = [n for n in desk.file.attention if n["code"] == notes.BY_LINE]
    return str(note["message"])


def test_a_value_is_one_line_above_the_button_and_in_the_log_without_its_values(
    papers: Desk,
) -> None:
    first, text = str(papers.office.fact(papers.file, "sic_code").value), loss_run(papers)
    name, _, _ = text.partition(": ")
    with papers.later(0):
        papers.changes("sic_code", "1711")
        papers.changes("sic_code", "1731")
        # What the decisions read, not the value between; once for both of them.
        assert above(papers) == [
            f"SIC code: {first}, now 1731. Changed after triage and after the endorsements were"
            " recommended. “Run the recommendations again”, at the top of this page, uses the"
            " new value.",
            text,
        ]
        assert [line["stays"] for line in page(papers)["warnings"]] == [None, None]
        papers.hands_off()
        lines = [
            "SIC code changed after triage and after the endorsements were recommended",
            "Loss run not by line",
        ]
        after = page(papers)
        assert after["warnings"] == []
        assert after["handed_off"]["settled"] == lines
        assert after["handed_off"]["changed_since"] == []
        entry = logged(papers)
        assert entry["summary"].endswith(f": Ready. 2 warnings settled: {'; '.join(lines)}")
        assert name.endswith(".xlsx")
        assert not [said for said in (first, "1711", "1731", name) if said in str(entry)]
        assert papers.says() == RESTS
        # The paper's warning stays to read, the value's does not.
        there = settled(papers, text)
        assert warned(papers) == [there]
        # One about a paper that comes later is not what the hand-off settled.
        combined_run(papers, 2023)
        [(later, open_), still] = warned(papers)
        assert (still, open_) == (there, False)
        assert later.endswith(text.partition(":")[2]) and later != text


def test_the_old_value_is_one_that_a_decision_named_beside_it_read(desk: Desk) -> None:
    first = str(desk.office.fact(desk.file, "sic_code").value)

    def line() -> tuple[str, str]:
        [found] = page(desk)["warnings"]
        assert found["text"].startswith(
            "Changed after triage and after the endorsements were recommended."
        )
        return found["was"], found["now"]

    with desk.later(0):
        desk.changes("sic_code", "1711")
        assert line() == (first, "1711")
        desk.book.post(desk.file, "endorsements/run-again")
        # Only the person's decision after triage still rests on the old value.
        [left] = page(desk)["warnings"]
        assert (left["was"], left["now"]) == (first, "1711")
        assert left["text"] == "Changed after triage."
        desk.changes("sic_code", "1731")
        # The endorsements read the one between.
        assert line() == ("1711", "1731")


def test_a_change_after_it_stands_beside_the_hand_off_whoever_made_it(desk: Desk) -> None:
    with desk.later(0):
        desk.changes("sic_code", "1711")
        desk.hands_off()
    with desk.later():
        desk.changes("sic_code", "1731", who="priya")
        [change] = page(desk)["handed_off"]["changed_since"]
        assert (change["label"], change["was"], change["now"]) == ("SIC code", "1711", "1731")
        assert change["by"].startswith("Priya ")
        assert change["at"].startswith(desk.day.isoformat())
        place = str(desk.office.fact(desk.file, "sic_code").subject_id)
        assert (change["field"], change["subject_id"]) == ("sic_code", place)
        # It is open again on the file.
        assert {text.split(" since ")[0] for text, done in warned(desk) if not done} == {
            "Sic code has changed"
        }
        # It calls nobody: they made it themselves.
        assert desk.says() == RESTS


def test_what_changed_after_the_last_hand_off_says_so_when_the_file_is_taken_back(
    desk: Desk,
) -> None:
    with desk.later(0):
        desk.hands_off()
    with desk.later():
        desk.changes("sic_code", "1711")
        # The program has no button for this way back.
        move_stage(desk.book.db, desk.file, Stage.IN_REVIEW)
        [line] = above(desk)
        assert " and after the last hand-off. “Run the recommendations again”, at the top" in line


def corrects_insured(desk: Desk, field: str, value: str | None) -> None:
    """A colleague corrects a value of the insured itself, and clearance looks again."""
    fact = desk.book.db.scalars(
        select(Fact).where(
            Fact.submission_id == desk.file.id,
            Fact.subject_id == desk.file.insured_id,
            Fact.field == field,
        )
    ).one()
    done = desk.book.client.post(
        f"/api/facts/{fact.id}/override",
        headers=desk.book.sign_in("constance"),
        json={"value": value, "reason": "The broker said so"},
    )
    assert done.is_success, done.text
    desk.book.db.expire_all()
    engine.run(desk.book.db, desk.file)


def clearance(desk: Desk) -> Row:
    found = desk.book.client.get(
        f"/api/submissions/{desk.file.id}/clearance", headers=desk.book.reader
    )
    assert found.status_code == 200, found.text
    shown: Row = found.json()
    return shown


def raises_a_flag(desk: Desk) -> Submission:
    """Its tax ID is that of a file received before it, whose insured's name ends with a full
    stop. A flag against another file was raised in the same way, and resolved."""
    for number in (42, 22):
        other = desk.book.file(number)
        assert other.insured
        corrects_insured(desk, "tax_id", other.insured.tax_id)
        [flag] = [f for f in clearance(desk)["findings"] if f["finding"]["status"] == "open"]
        if number == 42:
            answer = {"resolution": "not_the_same", "reason": "Another owner"}
            desk.book.post(desk.file, f"clearance/{flag['finding']['id']}/resolve", **answer)
    return other


HOLDS = " The hand-off waits until a person decides."
STAYS = " This stays open after the hand-off."


def test_what_the_click_cannot_settle_stands_first_and_stays_out_of_the_log(desk: Desk) -> None:
    book = desk.book
    with desk.later(0):
        request_items(book, desk.file)
    with desk.later(8):
        follow_up_job(book.db, book.org, desk.day)
        assert raises_a_flag(desk).insured.legal_name == "Ironvale Investments Inc."
        corrects_insured(desk, "legal_name", "Karvella Shipping Holding LLC")
        # A match nobody has decided holds the hand-off, and says so itself.
        match, *_ = page(desk)["warnings"]
        assert match["text"].startswith("Possible sanctions match: Karvella Shipping Holding LLC")
        assert match["text"].endswith(HOLDS) and match["stays"] == "clearance"
        [found] = clearance(desk)["sanctions"]
        answer = {"resolution": "confirmed_match", "reason": "The same address"}
        book.post(desk.file, f"clearance/sanctions/{found['id']}/resolve", **answer)
        match, flag, follow_up, *settled = page(desk)["warnings"]
        assert match["text"].startswith("Confirmed sanctions match: Karvella Shipping Holding LLC")
        assert match["text"].endswith(f". A person decides what follows.{STAYS}")
        assert flag["text"] == (
            "Clearance flag: possibly the same insured as Ironvale Investments Inc."
            " After the hand-off it can no longer be resolved."
        )
        assert follow_up["text"] == (
            "A follow-up to the broker is ready to copy. The request stays open after the hand-off."
        )
        assert [w["stays"] for w in (match, flag, follow_up)] == [
            "clearance",
            "clearance",
            "drafts",
        ]
        assert [(w["label"], w["text"], w["stays"]) for w in settled] == [
            ("Federal tax ID", "Changed after clearance.", None),
            ("Legal name", "Changed after clearance.", None),
        ]
        desk.hands_off()
        names = "Federal tax ID changed after clearance; Legal name changed after clearance"
        assert logged(desk)["summary"].endswith(f": Ready. 2 warnings settled: {names}")
        # There is no button any more that they could stand above.
        assert page(desk)["warnings"] == []
        assert warned(desk) == [(match["text"].removesuffix(f".{STAYS}"), False)]
        # The match alone calls: the follow-up was ready before the hand-off.
        handed = f"handed off on {in_the_list(desk.day)}"
        assert desk.says() == ("needs_you", "1 item needs attention", [handed])
        assert desk.book.row(desk.file)["work"] == ["attention"]


def test_a_flag_names_no_file_that_the_reader_may_not_open(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An installation shows an underwriter their own files only (`test_limited_reader`)."""
    book = desk.book
    with desk.later(0):
        other = raises_a_flag(desk)
        other.assigned_underwriter_id = seeded(book.db, "Dexter").id
        book.db.flush()
        book.reader = through_gateway(book.client, monkeypatch, book.db, book.uw)
        flag, value = above(desk)
        assert value.startswith("Federal tax ID: ")
        assert flag == (
            "Clearance flag: a possible conflict with another file."
            " After the hand-off it can no longer be resolved."
        )


def test_a_red_flag_nobody_confirmed_is_named_and_settled(desk: Desk, flagged: Submission) -> None:
    assert flagged.id == desk.file.id
    with desk.later(0):
        assert above(desk) == ["1 red flag is not confirmed."]
        desk.hands_off()
        assert logged(desk)["summary"].endswith(". 1 warning settled: 1 red flag is not confirmed")
        assert desk.says() == RESTS


def test_a_file_without_warnings_is_handed_off_as_before(desk: Desk) -> None:
    with desk.later(0):
        assert page(desk)["warnings"] == []
        desk.hands_off()
        entry = logged(desk)
        assert entry["summary"].endswith(": Ready")
        assert set(entry["details"]) == {"endorsements", "evaluation_id", "note"}
        assert page(desk)["handed_off"]["settled"] == []
        assert desk.says() == RESTS


def test_rules_still_to_be_approved_are_nothing_the_click_settles(desk: Desk) -> None:
    db = desk.book.db
    for version in db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.ENDORSEMENT_RULES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ):
        version.status = VersionStatus.SUPERSEDED
    with desk.later(0):
        desk.changes("sic_code", "1711")
        # As the start of a review does.
        endorsements.recommend(db, desk.file, trigger=EvaluationTrigger.REVIEW_STARTED)
        waits = (endorsements.WAITING_WORDS, False)
        before = page(desk)
        assert before["waiting"] == endorsements.WAITING_WORDS
        assert [line["label"] for line in before["warnings"]] == ["SIC code"]
        assert waits in warned(desk)
        desk.hands_off()
        after = page(desk)
        # It says so at the top of the page as before, and nobody is told that it is settled.
        assert after["waiting"] == endorsements.WAITING_WORDS
        assert len(after["handed_off"]["settled"]) == 1
        assert ". 1 warning settled: SIC code" in logged(desk)["summary"]
        assert warned(desk) == [waits]
        assert desk.says() == RESTS


def test_a_value_that_stands_in_several_places_is_one_line_with_its_last_change(
    states: States,
) -> None:
    states.decided({"state": "OH"})
    move_stage(states.book.db, states.file, Stage.IN_REVIEW, user=states.book.uw)

    def line() -> tuple[str, str]:
        [found] = [w for w in page(states)["warnings"] if w["label"] == "State"]
        return found["was"], found["now"]

    states.sets("insured", "DE")
    assert line() == (states.home, "DE")
    states.sets("location", "IN")
    assert line() == ("OH", "IN")
    states.sets("location", "OH")
    assert line() == (states.home, "DE")
    states.hands_off()
    assert not [text for text, _ in warned(states) if text.startswith("State ")]
    with states.later():
        # What was settled for the one place says nothing of the other.
        states.sets("location", "VT")
        assert [done for text, done in warned(states) if text.startswith("State ")] == [False]
        [since] = page(states)["handed_off"]["changed_since"]
        assert (since["was"], since["now"]) == ("OH", "VT")
        assert states.says() == ("needs_you", "Changed since the hand-off", [])


def test_a_deleted_paper_leaves_none_of_its_values_above_the_button_or_in_the_log(
    desk: Desk,
) -> None:
    book, office = desk.book, desk.office
    with desk.later(0):
        office.headers = book.sign_in("constance")
        said = office.application(coverage__general_liability__governing_state="VT")
        email = office.adds(desk.file, said)
        assert [w["now"] for w in page(desk)["warnings"]] == ["VT"]
        # A decision that read it, and a person who corrects it afterwards.
        reads = [("submission", desk.file.id, STATE)]
        record_basis(book.db, desk.file, DecisionKind.LINE_DROPPED, reads)
        desk.changes(STATE, "ME")
        assert "VT" in {c["read"] for c in notes.changes(desk.file)}
        office.deletes(email)
        desk.file = book.db.get_one(Submission, desk.file.id)
        # What stays can be the change of either decision that read the value.
        gone = "a deleted value"
        assert [(c["read"], c["was"]) for c in notes.changes(desk.file)] == [(gone, gone)]
        assert "VT" not in str(page(desk)["warnings"])
        desk.hands_off()
        assert "VT" not in str(logged(desk))
        assert desk.says() == RESTS


def test_warnings_written_before_this_change_keep_their_words(desk: Desk) -> None:
    db, file = desk.book.db, desk.file
    with desk.later(0):
        first = desk.office.fact(file, "sic_code").value
        desk.changes("sic_code", "1711")
        written = file.attention
        # First without what the decision read, then, older still, without the change.
        file.attention = [
            {**n, "changed": [{k: v for k, v in c.items() if k != "read"} for c in n["changed"]]}
            for n in written
        ]
        db.flush()
        assert [line.split(". ")[0] for line in above(desk)] == [f"SIC code: {first}, now 1711"]
        file.attention = [{k: v for k, v in n.items() if k != "changed"} for n in written]
        db.flush()
        lines = above(desk)
        assert len(lines) == 2 and all(line.startswith("Sic code has changed") for line in lines)
        desk.book.post(file, "hand-off", note="Ready?")
        assert logged(desk)["summary"].endswith(
            ": Ready? 2 warnings settled: SIC code changed after the endorsements were recommended;"
            " SIC code changed after triage"
        )
        assert warned(desk) == []


def test_the_log_takes_no_words_from_a_warning_that_it_does_not_know(desk: Desk) -> None:
    said = "12 Alder Street, Fresno CA"
    old = {"code": "decision_may_not_hold", "decision": "triage", "fields": [said]}
    new = {"code": "something_new", "decision": said, "removed": said, "fields": [said]}
    with desk.later(0):
        for note in (old, new):
            words = {"severity": "warning", "message": f"{said} says something else"}
            desk.file.attention = [*desk.file.attention, note | words]
        desk.book.db.flush()
        assert above(desk) == [f"{said} says something else"] * 2
        desk.hands_off()
        entry = logged(desk)
        lines = ["Decision may not hold", "Something new"]
        assert [line["text"] for line in entry["details"]["settled"]] == lines
        assert said not in str(entry)


def test_a_premium_is_named_above_the_button_without_a_figure(desk: Desk) -> None:
    field = "requested_coverage.general_liability.expiring_premium"
    reads = [("submission", desk.file.id, field)]
    with desk.later(0):
        desk.changes(field, "71234")
        record_basis(desk.book.db, desk.file, DecisionKind.TRIAGE, reads)
        desk.changes(field, "81234")
        assert above(desk) == ["Expiring premium: one figure, now another. Changed after triage."]
        assert "1234" not in str(desk.file.attention)


def test_a_field_of_the_organisations_own_without_a_value_is_unknown(desk: Desk) -> None:
    db, file, field = desk.book.db, desk.file, "custom.liquor_share"
    made = desk.book.client.post(
        "/api/config/fields",
        headers=desk.book.sign_in("margarethe"),
        json={
            "key": "liquor_share",
            "label": "Liquor share",
            "type": "number",
            "scope": "submission",
        },
    )
    assert made.status_code == 201, made.text
    with desk.later(0):
        # A decision that found it missing, then one that read it.
        reads = [("submission", file.id, field)]
        record_basis(db, file, DecisionKind.TRIAGE, reads)
        facts.enter_value(db, file, field, "55", desk.book.uw)
        db.flush()
        assert [(c["read"], c["was"], c["now"]) for c in notes.changes(file)] == [
            ("unknown", "unknown", "55")
        ]
        record_basis(db, file, DecisionKind.TRIAGE, reads)
        db.delete(desk.office.fact(file, field))
        db.flush()
        [line] = page(desk)["warnings"]
        assert (line["was"], line["now"]) == ("55", "unknown")


def test_papers_that_disagree_are_still_named_on_the_overview(desk: Desk) -> None:
    office = desk.office
    with desk.later(0):
        office.headers = desk.book.sign_in("constance")
        said = {"locations[0]__number": "1", "locations[0]__street": "12 Alder Street"}
        listed = office.values({"street": "14 Birch Street"})
        office.adds(desk.file, office.application(**said), listed)
        [conflict] = on_file(desk)["conflicts"]
        assert "12 Alder Street" in conflict["message"] and conflict["message"] in above(desk)
        assert not conflict["settled"]
        desk.hands_off()
        [kept] = on_file(desk)["conflicts"]
        assert (kept["message"], kept["settled"]) == settled(desk, conflict["message"])
        entry = str(logged(desk))
        assert "Address differs" in entry
        assert not [w for w in ("Alder", "Birch", ".xlsx") if w in entry]


STREET = "742 Alder Street"
ADDRESS = {"street": STREET, "city": "Fresno", "state": "CA", "postal_code": "93701"}
GONE = "was removed since the endorsement selection: the decision may no longer hold"
WILDFIRE: Row = {
    "name": "Wildfire",
    "rule_set": "Hazards",
    "applies_to": "location",
    "line": "general_liability",
    "conditions": [
        {"field": "state", "is": "equals", "value": "CA"},
        {"field": "grade_wildfire", "is": "equals", "value": "very_high"},
    ],
    "outcome": "recommend",
    "message": "High brush",
}


class Premises:
    """One a later paper brings. An approved endorsement rule reads its state and its grade."""

    def __init__(self, desk: Desk, follow: Callable[[], None]) -> None:
        self.desk, self.follow = desk, follow

    def says(self, path: str, who: str = "constance", **data: Any) -> Row:
        client, headers = self.desk.book.client, self.desk.book.sign_in(who)
        done = client.post(path, headers=headers, json=data)
        assert done.is_success, done.text
        answer: Row = done.json()
        self.follow()
        return answer

    def rule(self) -> None:
        client, owner = self.desk.book.client, self.desk.book.sign_in("margarethe")
        loaded = client.post(
            "/api/config/versions/load",
            headers=owner,
            data={"kind": "endorsement_rules"},
            files={"file": ("rules.xlsx", ENDORSEMENT_RULES.read_bytes())},
        )
        assert loaded.status_code == 201, loaded.text
        version = f"/api/config/versions/{loaded.json()['id']}"
        code = self.desk.book.db.scalars(select(Endorsement.code)).first()
        self.says(f"{version}/rules", "margarethe", **WILDFIRE, endorsement_code=code)
        self.says(f"{version}/decide-all", "margarethe", decision="confirmed")
        submitted = self.says(f"{version}/submit", "margarethe")
        self.says(f"{version}/approve", "silas", round=submitted["approvals"][-1]["round"])

    def arrives(self, **more: Any) -> uuid.UUID:
        office = self.desk.office
        office.headers = self.desk.book.sign_in("constance")
        row = {"location_number": 9, "building_number": 1}
        return office.adds(self.desk.file, office.values(row | more))

    def graded(self) -> None:
        file = f"/api/submissions/{self.desk.file.id}"
        self.says(f"{file}/property/grades", "priya")
        self.says(f"{file}/endorsements/run-again", "priya")

    def removed(self) -> None:
        [place] = self.desk.book.db.scalars(
            select(Location.id).where(
                Location.submission_id == self.desk.file.id, Location.number == 9
            )
        )
        path = f"/api/submissions/{self.desk.file.id}/rows/locations/{place}/remove"
        self.says(path, "priya", reason="Sold")

    def deleted(self, email: uuid.UUID) -> None:
        self.desk.office.headers = self.desk.book.sign_in("constance")
        self.desk.office.deletes(email)
        self.follow()
        self.desk.file = self.desk.book.db.get_one(Submission, self.desk.file.id)


@pytest.fixture
def premises(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> Premises:
    waiting: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "run", waiting.append)

    def follow() -> None:
        """What follows a change runs once it is saved, as in an installed copy."""
        desk.book.db.commit()
        while waiting:
            job = waiting.pop(0)
            file = desk.book.db.get_one(Submission, job.submission_id)
            listeners.resolve(job.target)(desk.book.db, file, job.payload)
            desk.book.db.commit()

    made = Premises(desk, follow)
    made.rule()
    return made


@pytest.mark.parametrize("deleted", ["before the hand-off", "after it", "after it, but named"])
def test_a_removed_premises_is_named_while_its_paper_is_there_and_never_in_the_log(
    premises: Premises, deleted: str
) -> None:
    desk = premises.desk
    with desk.later(0):
        email = premises.arrives(**ADDRESS, stories=2)
        other = premises.arrives(location_number=8, stories=1)
        if deleted == "after it, but named":
            # Another paper has a building there, so the premises itself stays.
            premises.arrives(building_number=2, stories=3)
        premises.graded()
        premises.removed()
        when = "after the endorsements were recommended"
        again = f"now unknown. Changed {when}. {settled_by.RUN_AGAIN}"
        named = [f"State: CA, {again}", f"Premises 9 ({STREET}, Fresno CA) {GONE}"]
        bare = [f"State: a deleted value, {again}", f"Premises 9 {GONE}"]
        premises.deleted(other)
        assert above(desk) == named
        if deleted == "before the hand-off":
            premises.deleted(email)
            assert above(desk) == bare
        desk.hands_off()
        lines = [f"State changed {when}", f"A premises was removed {when}"]
        assert page(desk)["handed_off"]["settled"] == lines
        assert logged(desk)["summary"].endswith(f": Ready. 2 warnings settled: {'; '.join(lines)}")
        if deleted != "before the hand-off":
            premises.deleted(email)
        for said in (logged(desk), page(desk), on_file(desk), desk.file.attention):
            assert STREET not in str(said) and "Fresno" not in str(said)
        # What was settled stays settled: the values went with the removal, not with the paper.
        assert warned(desk) == []
        assert page(desk)["handed_off"]["changed_since"] == []
        assert desk.says() == RESTS


@pytest.mark.parametrize("outcome", ["bound", "lost", "withdrawn", None])
def test_they_stay_settled_with_the_outcome_and_are_open_again_when_taken_back(
    papers: Desk, outcome: str | None
) -> None:
    text = loss_run(papers)
    with papers.later(0):
        papers.changes("sic_code", "1711")
        lines = above(papers)
        papers.hands_off()
        if outcome:
            said = {"kind": outcome, "occurred_on": papers.day.isoformat()}
            papers.book.post(papers.file, "outcomes", **said)
            assert papers.file.stage == outcome
            assert warned(papers) == [settled(papers, text)]
        else:
            move_stage(papers.book.db, papers.file, Stage.IN_REVIEW)
            assert (text, False) in warned(papers) and len(warned(papers)) == 3
            # The hand-off read it as well, and nothing changed after it.
            assert above(papers) == lines


@pytest.mark.parametrize("taken_back", [False, True])
def test_withdrawn_from_the_review_settles_nothing(papers: Desk, taken_back: bool) -> None:
    text = loss_run(papers)
    with papers.later(0):
        papers.changes("sic_code", "1711")
        if taken_back:
            papers.hands_off()
            move_stage(papers.book.db, papers.file, Stage.IN_REVIEW)
        before = warned(papers)
        papers.book.post(papers.file, "withdraw", reason="The insured stays where it is")
        assert papers.file.stage == Stage.WITHDRAWN
        assert warned(papers) == before
        assert (text, False) in before and not [done for _, done in before if done]
