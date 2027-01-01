"""An open clearance flag holds the hand-off until somebody has decided it, and says nothing
of a file that its underwriter may not open (whole-path 10.3, B2; depth contract 15, F3)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, cast

import pytest
from app.clearance import engine, wording
from app.enums import ClearanceKind, ClearanceResolution, FindingStatus, RoleKey, Stage
from app.handoff.endorsements import Refused
from app.handoff.handoff import hand_off
from app.models import Broker, ClearanceFinding, Submission, User
from app.workflow.clearance import resolve_clearance
from app.workflow.moves import move_stage
from sqlalchemy import select
from test_after_a_deletion import office as office
from test_after_a_hand_off import RESTS, Desk, restricted
from test_after_a_hand_off import asked_behind_a_gateway_too as asked_behind_a_gateway_too
from test_after_a_hand_off import desk as desk
from test_ingestion import key as key
from test_limited_reader import Headers, every_address, person, seeded, through_gateway
from test_needs_you import book as book
from test_settled_by_a_hand_off import Row, clearance, corrects_insured

WHO = "An underwriting manager decides a clearance flag first"
HIDDEN = f"{WHO}, because it is about a file you cannot open"
# Where a limited reader is told something of their file.
PARTS = ("", "/overview", "/clearance", "/handoff", "/activity", "/renewal", "/triage")


def told(desk: Desk, path: str = "") -> Row:
    answer = desk.book.client.get(
        f"/api/submissions/{desk.file.id}{path}", headers=desk.book.reader
    )
    assert answer.status_code == 200, answer.text
    found: Row = answer.json()
    return found


def refused(desk: Desk) -> str:
    """The hand-off itself refuses, and the page is told the same beforehand."""
    answer = desk.book.client.post(
        f"/api/submissions/{desk.file.id}/hand-off", headers=desk.book.reader, json={}
    )
    assert answer.status_code == 409, answer.text
    assert desk.file.stage == Stage.IN_REVIEW
    why = str(answer.json()["detail"])
    file = told(desk)
    [action] = [a for a in file["allowed_actions"] if a["name"] == "hand_off"]
    assert (action["allowed"], action["reason"], file["hold"]["reason"]) == (False, why, why)
    return why


def alike(desk: Desk, number: int = 22) -> Submission:
    """A corrected tax ID makes the insured look like that of an earlier file."""
    other = desk.book.file(number)
    assert other.insured and other.received_at < desk.file.received_at
    other.assigned_underwriter_id = desk.book.uw.id
    corrects_insured(desk, "tax_id", other.insured.tax_id)
    return other


def flags(desk: Desk) -> list[Row]:
    return [f for f in clearance(desk)["findings"] if f["finding"]["status"] == "open"]


def decides(desk: Desk, answer: str = "not_the_same", who: str = "priya") -> Row:
    found = desk.book.client.get(
        f"/api/submissions/{desk.file.id}/clearance", headers=desk.book.sign_in(who)
    ).json()["findings"]
    flag = next(f for f in found if f["finding"]["status"] == "open" and f["can_resolve"])
    done = desk.book.client.post(
        f"/api/submissions/{desk.file.id}/clearance/{flag['finding']['id']}/resolve",
        headers=desk.book.sign_in(who),
        json={"resolution": answer, "reason": "Another owner"},
    )
    assert done.status_code == 200, done.text
    result: Row = done.json()
    return result


def raised(desk: Desk, other: Submission, kind: ClearanceKind, **basis: Any) -> ClearanceFinding:
    flag = ClearanceFinding(
        organisation_id=desk.file.organisation_id,
        submission_id=desk.file.id,
        kind=kind,
        other_submission_id=other.id,
        other_insured_id=other.insured_id if kind == ClearanceKind.SAME_INSURED else None,
        basis={"other_reference": other.reference, **basis},
        status=FindingStatus.OPEN,
    )
    desk.book.db.add(flag)
    desk.book.db.flush()
    return flag


def test_an_open_flag_holds_the_hand_off_until_it_is_decided(desk: Desk) -> None:
    with desk.later(0):
        assert told(desk)["hold"] is None
        name = alike(desk).insured.legal_name
        about = f"ossibly the same insured as {name}"
        assert refused(desk) == f"Decide the clearance flag first: p{about}"
        assert told(desk)["hold"]["count"] == 1
        # It calls instead of the changed value that raised it, and "Next" leads to it.
        assert desk.says() == ("needs_you", "1 clearance flag to decide", ["effective in 10 days"])
        row = desk.book.row(desk.file)
        assert (row["text"], row["waits"]) == (f"P{about} · holds the hand-off", False)
        codes = {w["code"] for w in told(desk, "/handoff")["warnings"]}
        assert codes == {"decision_may_not_hold"}
        assert decides(desk)["hold"] is None
        # Their own decision is no news to them.
        assert desk.book.row(desk.file)["new"] is False
        desk.hands_off()
        assert desk.says() == RESTS


@pytest.mark.parametrize("opens", [True, False])
def test_the_hand_off_asks_again_itself(desk: Desk, opens: bool) -> None:
    """A flag can come after the action was offered: it is refused in the reader's words too."""
    db, reader = desk.book.db, desk.book.uw
    with desk.later(0):
        other = alike(desk)
        about = f"possibly the same insured as {other.insured.legal_name}"
        why = f"Decide the clearance flag first: {about}"
        if not opens:
            other.assigned_underwriter_id, why = seeded(db, "Dexter").id, HIDDEN
            db.flush()
        with pytest.raises(Refused) as said:
            restricted(db, reader, lambda: hand_off(db, desk.file, reader))
        assert (str(said.value), desk.file.stage) == (why, Stage.IN_REVIEW)


def test_about_a_file_they_cannot_open_it_waits_for_a_manager(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    book = desk.book
    with desk.later(0):
        other = alike(desk)
        other.assigned_underwriter_id = seeded(book.db, "Dexter").id
        desk.file.effective_date = desk.day + timedelta(days=60)
        book.reader = through_gateway(book.client, monkeypatch, book.db, book.uw)
        assert refused(desk) == HIDDEN
        file = told(desk)
        assert (file["hold"]["count"], file["flag_open"]) == (0, None)
        [flag] = flags(desk)
        assert flag["why"] == "A possible conflict with another file" and not flag["can_resolve"]
        assert flag["elsewhere"] == (
            "An underwriting manager decides this, because it is about a file you cannot open."
            " They find it in Clearance."
        )
        row = book.row(desk.file)
        assert (row["group"], row["title"]) == ("waiting", "Waiting on a clearance decision")
        assert row["text"].startswith("By an underwriting manager · since ") and row["waits"]
        # The one that the nightly run writes, which nobody signed in for.
        assert book.entry(desk.file)["line"].endswith(" · waiting on a clearance decision")
        # A wait of its own comes first, as on the overview.
        due = (desk.day + timedelta(days=9)).isoformat()
        book.post(desk.file, "waiting-on", party="broker", thing="loss runs", due_on=due)
        row = book.row(desk.file)
        assert (row["title"], row["also"]) == (
            "Waiting on the broker", ["waiting on a clearance decision"],
        )  # fmt: skip


@pytest.mark.parametrize("kind", [ClearanceKind.SAME_INSURED, ClearanceKind.COMPETING_BROKER])
def test_no_answer_tells_of_a_file_they_cannot_open(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, kind: ClearanceKind
) -> None:
    """Every address that takes their file, the queues, the brief and each refusal: while the
    flag is open, when they try to decide it themselves and once a manager has."""
    book = desk.book
    with desk.later(0):
        other = book.file(22)
        here = {"street": "1 Test Row", "city": "Testville", "state": "GA", "postal_code": "30001"}
        broker = Broker(
            organisation_id=book.org.id, name="Zyxwell Brokerage", appointed=True, **here
        )
        book.db.add(broker)
        book.db.flush()
        other.broker_id, other.producer_id, other.office_id = broker.id, None, None
        book.db.flush()
        book.db.expire_all()
        if kind == ClearanceKind.SAME_INSURED:
            alike(desk)
        else:
            policy = {"incumbent": "other", "incumbent_broker": broker.name}
            raised(desk, other, kind, other_broker=broker.name, **policy)
        other.assigned_underwriter_id = seeded(book.db, "Dexter").id
        decides_it = person(book.db, cast(Any, book), RoleKey.UNDERWRITING_MANAGER)
        about = [other.insured.legal_name, other.reference, broker.name]
        ids = [str(other.id), str(other.insured_id), str(broker.id)]
        answers = [kind.value, "ossibly the same", "xpiring policy", "ompeting"]
        answer = "not_the_same" if kind == ClearanceKind.SAME_INSURED else "carry_on"
        words = {"not_the_same": "Not the same insured", "carry_on": "Carry on"}[answer]
        reason = f"Spoke to {other.insured.legal_name}"
        secrets = [*about, *ids, *answers, answer, words.lower(), words, decides_it.name]

        def signs_in(user: User) -> Headers:
            return through_gateway(book.client, monkeypatch, book.db, user)

        book.reader = signs_in(book.uw)
        addresses = [*every_address(desk.file.id), "/submissions/needs-you"]

        def says_nothing() -> None:
            book.write()
            heard = {}
            for address in addresses:
                got = book.client.get(f"/api{address}", headers=book.reader)
                assert got.status_code < 500, f"{address}: {got.text}"
                if got.status_code == 200:
                    heard[address] = got.text
            assert {*heard} >= {f"/submissions/{desk.file.id}{part}" for part in PARTS}
            assert [(a, s) for a, text in heard.items() for s in secrets if s in text] == []

        says_nothing()
        # A manager reads there what is kept from them.
        manager = signs_in(decides_it)
        found = book.client.get(f"/api/submissions/{desk.file.id}/clearance", headers=manager)
        assert all(word in found.text for word in [other.reference, kind.value])
        [flag] = [f for f in found.json()["findings"] if f["can_resolve"]]
        path = f"/api/submissions/{desk.file.id}/clearance/{flag['finding']['id']}/resolve"
        # Tried without the page, whatever the answer: each is refused in the same words.
        book.reader = signs_in(book.uw)
        for resolution in ClearanceResolution:
            tried = {"resolution": resolution, "reason": "Trying"}
            refusal = book.client.post(path, headers=book.reader, json=tried)
            assert (refusal.status_code, refusal.json()["detail"]) == (
                422, "The other file is unavailable",
            )  # fmt: skip
        decided = {"resolution": answer, "reason": reason}
        done = book.client.post(path, headers=signs_in(decides_it), json=decided)
        assert done.status_code == 200, done.text
        book.reader = signs_in(book.uw)
        row = book.row(desk.file)
        assert (row["group"], row["title"], row["text"]) == (
            "needs_you", "Clearance flag decided", "",
        )  # fmt: skip
        assert told(desk)["hold"] is None
        assert {f["elsewhere"] for f in clearance(desk)["findings"]} == {None}
        secrets.append(reason)
        says_nothing()


def test_waiting_for_a_manager_it_is_not_forgotten(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    book = desk.book
    with desk.later(0):
        other = alike(desk)
        other.assigned_underwriter_id = seeded(book.db, "Dexter").id
        desk.file.effective_date = desk.day + timedelta(days=60)
        book.db.flush()
    with desk.later(14):
        book.reader = through_gateway(book.client, monkeypatch, book.db, book.uw)
        row = book.row(desk.file)
        assert (row["group"], row["title"]) == ("needs_you", "Nothing has moved")
        # It counts, and "Next" still passes over it: there is nothing here for them to do.
        assert row["waits"] and "waiting on a clearance decision" in row["also"]
        assert book.entry(desk.file)["group"] == "needs_you"
        theirs = [f["group"] for f in book.picture()["files"]].count("needs_you")
        book.manager = through_gateway(
            book.client, monkeypatch, book.db, seeded(book.db, "Constance")
        )
        team = book.picture(manager=True)["team"]["underwriters"]
        assert [r["needs_them"] for r in team if r["user_id"] == str(book.uw.id)] == [theirs]


def test_a_match_is_decided_before_a_flag(desk: Desk) -> None:
    book = desk.book

    def decides_match() -> None:
        [found] = clearance(desk)["sanctions"]
        answer = {"resolution": "not_a_match", "reason": "Another company"}
        book.post(desk.file, f"clearance/sanctions/{found['id']}/resolve", **answer)

    with desk.later(0):
        other = alike(desk)
        corrects_insured(desk, "legal_name", "Karvella Shipping Holding LLC")
        assert refused(desk).startswith("A possible sanctions match waits on a person")
        assert (told(desk)["hold"]["what"], told(desk)["hold"]["count"]) == ("match", 1)
        # A flag that they cannot decide does not keep "Next" from the match, which they can.
        other.assigned_underwriter_id = seeded(book.db, "Dexter").id
        book.db.flush()
        assert restricted(book.db, book.uw, lambda: book.row(desk.file))["waits"] is False
        decides_match()
        assert restricted(book.db, book.uw, lambda: book.row(desk.file))["waits"] is True
        assert refused(desk).startswith("Decide the clearance flag first: possibly the same")
        assert told(desk)["hold"]["what"] == "flag"


def second(desk: Desk, kind: ClearanceKind) -> Submission:
    """Another earlier file, which clearance flags beside the one of `alike`."""
    other = desk.book.file(42)
    other.assigned_underwriter_id = desk.book.uw.id
    other.received_at = desk.file.received_at - timedelta(days=5)
    if kind == ClearanceKind.SAME_INSURED:
        first = desk.book.file(22).insured
        other.insured.tax_id, other.insured.same_as_insured_id = first.tax_id, None
    else:
        other.insured_id, other.broker_id = desk.file.insured_id, desk.file.broker_id
        other.lines, other.stage = [*desk.file.lines], Stage.IN_REVIEW
        other.effective_date = desk.file.effective_date
    desk.book.db.flush()
    return other


@pytest.mark.parametrize("kind", [ClearanceKind.SAME_INSURED, ClearanceKind.DUPLICATE])
@pytest.mark.parametrize("first", ["the underwriter", "the manager"])
def test_of_two_flags_each_is_decided_by_who_may(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, kind: ClearanceKind, first: str
) -> None:
    book = desk.book
    with desk.later(0):
        other = second(desk, kind)
        known = alike(desk)
        assert refused(desk) == "Decide the 2 clearance flags first"
        assert desk.says()[:2] == ("needs_you", "2 clearance flags to decide")
        other.assigned_underwriter_id = seeded(book.db, "Dexter").id
        manager = seeded(book.db, "Constance")

        def decides_about(user: User, file: Submission, answer: str) -> str:
            headers = through_gateway(book.client, monkeypatch, book.db, user)
            path = f"/api/submissions/{desk.file.id}/clearance"
            found = book.client.get(path, headers=headers).json()["findings"]
            [flag] = [
                f["finding"]["id"]
                for f in found
                if f["finding"]["other_submission_id"] == str(file.id)
            ]
            done = book.client.post(
                f"{path}/{flag}/resolve",
                headers=headers,
                json={"resolution": answer, "reason": "Another owner"},
            )
            assert done.status_code == 200, done.text
            book.reader = through_gateway(book.client, monkeypatch, book.db, book.uw)
            return done.text

        def own() -> str:
            return decides_about(book.uw, known, "not_the_same")

        def theirs() -> str:
            answer = "not_the_same" if kind == ClearanceKind.SAME_INSURED else "carry_on"
            return decides_about(manager, other, answer)

        # Of the two, only the one they may decide is counted and named.
        book.reader = through_gateway(book.client, monkeypatch, book.db, book.uw)
        about = f"possibly the same insured as {known.insured.legal_name}"
        why = f"Decide the clearance flag first: {about}"
        assert told(desk)["hold"] == {"what": "flag", "reason": why, "count": 1}

        if first == "the underwriter":
            answered = own()
            # Not found in their own view is not gone: it waits for who may look.
            assert other.reference not in answered and str(other.id) not in answered
            assert told(desk)["hold"] == {"what": "flag", "reason": HIDDEN, "count": 0}
            assert refused(desk) == HIDDEN
            theirs()
        else:
            theirs()
            assert refused(desk).startswith("Decide the clearance flag first: possibly the same")
            assert told(desk)["hold"]["count"] == 1
            own()
        assert told(desk)["hold"] is None
        desk.hands_off()


def test_what_their_own_view_cannot_find_stays_until_clearance_sees_every_file(desk: Desk) -> None:
    book = desk.book
    with desk.later(0):
        other = second(desk, ClearanceKind.SAME_INSURED)
        other.assigned_underwriter_id = seeded(book.db, "Dexter").id
        known = alike(desk)
        desk.file.stage = Stage.EXTRACTED
        book.db.flush()
        [own] = book.db.scalars(
            select(ClearanceFinding).where(
                ClearanceFinding.submission_id == desk.file.id,
                ClearanceFinding.other_submission_id == known.id,
            )
        )
        answer = (ClearanceResolution.NOT_THE_SAME, "Another owner", book.uw)
        restricted(book.db, book.uw, lambda: resolve_clearance(book.db, desk.file, own, *answer))
        about = [flag.other_submission_id for flag in engine.open_findings(book.db, desk.file)]
        assert (about, desk.file.stage) == ([other.id], Stage.EXTRACTED)
        # The two really no longer look alike: the next run in the background takes it back.
        other.insured.tax_id = "00-7777777"
        engine.run(book.db, desk.file)
        assert engine.open_findings(book.db, desk.file) == []
        assert desk.file.stage == Stage.CLEARED


def test_a_flag_about_a_file_they_may_open_goes_when_it_no_longer_fits(desk: Desk) -> None:
    book = desk.book
    with desk.later(0):
        other = second(desk, ClearanceKind.SAME_INSURED)
        known = alike(desk)
        found = {
            flag.other_submission_id: flag for flag in engine.open_findings(book.db, desk.file)
        }
        assert set(found) == {other.id, known.id}
        other.insured.tax_id = "00-7777777"
        answer = (ClearanceResolution.NOT_THE_SAME, "Another owner", book.uw)
        restricted(
            book.db,
            book.uw,
            lambda: resolve_clearance(book.db, desk.file, found[known.id], *answer),
        )
        assert engine.open_findings(book.db, desk.file) == []


def test_a_colleagues_decision_is_news(desk: Desk) -> None:
    with desk.later(0):
        alike(desk)
        desk.opens()
        decides(desk, who="constance")
        group, title, _ = desk.says()
        assert (group, title) == ("needs_you", "Clearance flag decided")
        row = desk.book.row(desk.file)
        assert (row["new"], row["text"]) == (True, "Not the same insured · by Constance Achterberg")
        # Decided in the list Clearance, without opening the file: the other stays news.
        raised(desk, desk.book.file(42), ClearanceKind.DUPLICATE)
        decides(desk, "carry_on")
        assert desk.book.row(desk.file)["title"] == "Clearance flag decided"
        desk.opens()
        assert desk.book.row(desk.file)["new"] is False


@pytest.mark.parametrize("looks", [False, True])
def test_a_decision_is_news_only_once_nothing_waits_for_somebody_else(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, looks: bool
) -> None:
    """One answer of two raises the next flag at once. The list calls its underwriter when
    there is something for them to do, and does not say which answer was given."""
    book = desk.book
    with desk.later(0):
        other = alike(desk)
        other.stage, other.broker_id = Stage.IN_REVIEW, desk.file.broker_id
        other.lines, other.effective_date = [*desk.file.lines], desk.file.effective_date
        other.assigned_underwriter_id = seeded(book.db, "Dexter").id
        desk.file.effective_date = other.effective_date = desk.day + timedelta(days=60)
        # Once its clearance has run out, a file no longer counts as a clash.
        other.cleared_until = desk.file.cleared_until
        manager = seeded(book.db, "Constance")

        def manager_answers(answer: str) -> Row:
            book.reader = through_gateway(book.client, monkeypatch, book.db, manager)
            [flag] = [f for f in clearance(desk)["findings"] if f["can_resolve"]]
            path = f"clearance/{flag['finding']['id']}/resolve"
            book.post(desk.file, path, resolution=answer, reason="Another owner")
            book.reader = through_gateway(book.client, monkeypatch, book.db, book.uw)
            return book.row(desk.file)

        row = manager_answers("same_insured")
        assert len(flags(desk)) == 1
        assert (row["group"], row["title"]) == ("waiting", "Waiting on a clearance decision")
        assert row["new"] is False
        assert "flag_decided" not in {mark["kind"] for mark in book.entry(desk.file)["marks"]}
        if looks:
            opened = f"/api/submissions/{desk.file.id}/opened"
            assert book.client.post(opened, headers=book.reader).status_code == 200
        row = manager_answers("carry_on")
        assert (row["group"], row["title"]) == ("needs_you", "Clearance flag decided")
        assert (row["new"], row["text"]) == (True, "")
        assert "waiting on a clearance decision" not in row["also"]


def test_the_flags_that_hold_a_hand_off_stand_first_in_the_list(desk: Desk) -> None:
    """Then, as before, by how long each has waited."""
    book = desk.book
    with desk.later(0):
        stages = {42: Stage.CLEARED, 2: Stage.READY_FOR_RATING, 11: Stage.IN_REVIEW}
        for days, (number, stage) in enumerate(stages.items(), start=1):
            file, flag = book.file(number), raised(desk, book.file(22), ClearanceKind.DUPLICATE)
            file.stage, flag.submission_id = stage, file.id
            flag.created_at = desk.file.received_at - timedelta(days=days)
        raised(desk, book.file(22), ClearanceKind.DUPLICATE)
        holding = [book.file(11).reference, desk.file.reference]

        def listed(**how: str) -> list[Row]:
            page = book.client.get("/api/clearance", headers=book.manager, params=how).json()
            assert page["total"] == len(page["items"]) > 4
            rows: list[Row] = page["items"]
            return rows

        def files(rows: list[Row]) -> list[str]:
            return [row["submission"]["reference"] for row in rows]

        rows = listed()
        assert files(rows[:2]) == holding
        by_time = sorted(
            rows[2:], key=lambda row: (row["item"]["raised_at"], row["submission"]["reference"])
        )
        assert rows[2:] == by_time
        assert files(listed(order="asc")[:2]) == holding[::-1]
        # Asked for by name, it is by name.
        up, down = (listed(sort="insured", order=order) for order in ("asc", "desc"))
        names = [[row["submission"]["insured_name"] for row in rows] for rows in (up, down)]
        assert names[0] == names[1][::-1]


def test_held_as_too_early_holds_nothing(desk: Desk) -> None:
    with desk.later(0):
        raised(desk, desk.book.file(22), ClearanceKind.TOO_EARLY)
        assert told(desk)["hold"] is None
        desk.hands_off()


def test_a_later_brokers_file_does_not_hold_the_first(desk: Desk) -> None:
    with desk.later(0):
        later = desk.book.file(42)
        later.received_at = desk.file.received_at.replace(year=2027)
        desk.book.db.flush()
        corrects_insured(desk, "tax_id", later.insured.tax_id)
        assert flags(desk) == [] and told(desk)["hold"] is None


def test_handed_off_with_a_flag_open_nothing_is_taken_back(desk: Desk) -> None:
    book = desk.book
    with desk.later(0):
        desk.hands_off()
        other = alike(desk)
        about = f"possibly the same insured as {other.insured.legal_name}"
        file = told(desk)
        assert (file["stage"], file["hold"]) == ("ready_for_rating", None)
        assert file["flag_open"] == (
            f"A clearance flag is still open: {about.rstrip('.')}. Look at it before the file is"
            " rated."
        )
        assert "clearance_flag" not in {m["kind"] for m in book.entry(desk.file)["marks"]}
        other.assigned_underwriter_id = seeded(book.db, "Dexter").id
        book.db.flush()
        assert restricted(book.db, book.uw, lambda: told(desk)["flag_open"]) == (
            "A clearance flag is still open: a possible conflict with a file you cannot open."
            " Talk to an underwriting manager before the file is rated."
        )
        move_stage(book.db, desk.file, Stage.IN_REVIEW)
        assert refused(desk) == f"Decide the clearance flag first: {about}"


BASIS = {"other_broker": "Birchline", "incumbent_broker": "Dovetail"}
ALIKE = {"tax_id": "same", "address": "same"}


@pytest.mark.parametrize(
    ("kind", "basis", "said"),
    [
        (ClearanceKind.SAME_INSURED, ALIKE, "possibly the same insured as {insured}"),
        (ClearanceKind.DUPLICATE, {}, "possibly a duplicate of {reference}"),
        (ClearanceKind.SECOND_WHOLESALER, {}, "the same retailer also came through Birchline"),
        (ClearanceKind.COMPETING_BROKER, {}, "Birchline has sent in the same insured"),
        (
            ClearanceKind.COMPETING_BROKER,
            {"incumbent": "other"},
            "Dovetail holds the expiring policy",
        ),
    ],
)
def test_each_kind_says_what_it_is_and_has_an_answer_nobody_refuses(
    desk: Desk, kind: ClearanceKind, basis: Row, said: str
) -> None:
    with desk.later(0):
        other = desk.book.file(22)
        raised(desk, other, kind, **BASIS, **basis)
        words = said.format(insured=other.insured.legal_name, reference=other.reference)
        assert refused(desk) == f"Decide the clearance flag first: {words}"
        [flag] = flags(desk)
        free = {c["resolution"] for c in flag["choices"] if c["allowed"] and not c["ends"]}
        assert free & {ClearanceResolution.CARRY_ON, ClearanceResolution.NOT_THE_SAME}
        assert decides(desk, sorted(free)[0])["hold"] is None


@pytest.mark.parametrize(
    ("title", "named"),
    [
        ("Underwriting manager", "an underwriting manager"),
        ("Unit manager", "a unit manager"),
        ("CUO", "a CUO"),
        ("MGA manager", "an MGA manager"),
    ],
)
def test_who_decides_is_named_as_the_pages_name_a_role(title: str, named: str) -> None:
    assert wording.a_role(title) == named
