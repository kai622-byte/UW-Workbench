"""What a person limited to their own submissions is told about a submission they cannot
open: nothing, at any address that could carry it. An installation limits every role but
the underwriting manager and the CUO; the local app limits nobody, so these tests sign the
reader in through the gateway."""

from __future__ import annotations

import sys
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, get_args
from urllib.parse import quote

import pytest
from app import activity, storage
from app.auth.deps import SESSION_HEADER
from app.clearance import engine, window
from app.clearance.schemas import ClearanceTab
from app.config import get_settings
from app.db import get_db
from app.enums import (
    ActorType,
    EventActor,
    EventKind,
    LetterStatus,
    QueueTab,
    RoleKey,
    Stage,
)
from app.intake.pipeline import next_reference
from app.main import app
from app.models import (
    ActivityEvent,
    Broker,
    BrokerOfRecordLetter,
    ClearanceFinding,
    EmailSubmission,
    Event,
    InboundEmail,
    Role,
    Submission,
    User,
    UserRole,
)
from app.seed import EMAIL_DOMAIN
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).parent))
from test_clearance import (
    DAY,
    NOW,
    Book,
    _expiring,
    _letter_document,
    _open,
    _pair,
    _record,
    _renewal_pair,
    _unique,
    _wholesale,
)
from test_clearance import book as book
from test_clearance import on_day as on_day

Headers = dict[str, str]


# -- the people ------------------------------------------------------------------------


def give_role(db: Session, user: User, key: RoleKey) -> None:
    """Make `key` the person's one role."""
    role = db.scalars(
        select(Role).where(Role.organisation_id == user.organisation_id, Role.key == key)
    ).one()
    db.execute(delete(UserRole).where(UserRole.user_id == user.id))
    db.add(UserRole(organisation_id=user.organisation_id, user_id=user.id, role_id=role.id))
    db.flush()
    db.expire(user, ["roles"])


def person(db: Session, book: Book, key: RoleKey) -> User:
    """A new account with one role and a name found nowhere else."""
    token = uuid.uuid4().hex[:8]
    user = User(
        organisation_id=book.org.id,
        email=f"quenby.{token}@{EMAIL_DOMAIN}",
        name=f"Quenby {token}",
        is_active=True,
    )
    db.add(user)
    db.flush()
    give_role(db, user, key)
    return user


def seeded(db: Session, first_name: str) -> User:
    return db.scalars(select(User).where(User.name.startswith(first_name))).one()


def acting(client: TestClient, user: User) -> Headers:
    """Sign in to the local app, which limits nobody: for setting a case up."""
    response = client.post("/api/auth/dev-login", json={"email": user.email})
    assert response.status_code == 200, response.text
    return {SESSION_HEADER: response.json()["access_token"]}


def through_gateway(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db: Session, user: User
) -> Headers:
    """Sign a person in as an installation does, so that the app limits what they may read.
    From here on each request has a session of its own inside the test's transaction, as in
    an installation: what one loads, and the limit on what it reads, end with it."""

    def own_session() -> Iterator[Session]:
        with Session(
            bind=db.connection(),
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        ) as session:
            yield session
            session.commit()

    monkeypatch.setitem(app.dependency_overrides, get_db, own_session)
    tenant, object_id = str(uuid.uuid4()), str(uuid.uuid4())
    user.external_subject = f"{tenant}:{object_id}"
    db.flush()
    settings = get_settings()
    monkeypatch.setattr(settings, "auth_mode", "gateway")
    monkeypatch.setattr(settings, "installed_org", str(user.organisation_id))
    monkeypatch.setattr(settings, "installed_tenant", tenant)
    headers = {"X-Workbench-Tenant": tenant, "X-Workbench-Object": object_id}
    session = client.post("/api/auth/session", headers=headers)
    assert session.status_code == 200, session.text
    return {**headers, SESSION_HEADER: session.json()["access_token"]}


# -- the requests ----------------------------------------------------------------------


def read(client: TestClient, headers: Headers, path: str) -> Any:
    response = client.get(f"/api{path}", headers=headers)
    assert response.status_code == 200, f"{path}: {response.text}"
    return response.json()


def activity_of(client: TestClient, headers: Headers, file_id: uuid.UUID) -> list[Any]:
    entries: list[Any] = read(client, headers, f"/submissions/{file_id}/activity")
    return entries


def told(entries: Sequence[Any]) -> list[tuple[str, str, Any]]:
    """What the clearance and renewal entries of an activity list say."""
    return [
        (e["action"], e["summary"], e["details"])
        for e in entries
        if e["action"].startswith("clearance.") or e["action"] == "submission.renewal_marked"
    ]


def letters_of(client: TestClient, headers: Headers, file_id: uuid.UUID) -> list[Any]:
    letters: list[Any] = read(client, headers, f"/submissions/{file_id}/clearance")["letters"]
    return letters


def cleared_today(client: TestClient, headers: Headers) -> dict[str, Any]:
    """The rows of the Cleared today tab, by submission."""
    page = read(client, headers, "/clearance?tab=cleared_today&page_size=100")
    return {row["submission"]["id"]: row for row in page["items"]}


def resolve(
    client: TestClient,
    headers: Headers,
    file_id: uuid.UUID,
    resolution: str,
    reason: str,
    other_id: uuid.UUID | None = None,
) -> None:
    """Resolve the file's one open flag, or the one about `other_id`."""
    found = read(client, headers, f"/submissions/{file_id}/clearance")["findings"]
    [flag] = [
        f["finding"]
        for f in found
        if f["finding"]["status"] == "open"
        and (other_id is None or f["finding"]["other_submission_id"] == str(other_id))
    ]
    response = client.post(
        f"/api/submissions/{file_id}/clearance/{flag['id']}/resolve",
        headers=headers,
        json={"resolution": resolution, "reason": reason},
    )
    assert response.status_code == 200, response.text


def new_broker(db: Session, book: Book) -> int:
    """A broker no other submission has; its place in `book.brokers`."""
    broker = Broker(
        organisation_id=book.org.id,
        name=f"Zyxwell {uuid.uuid4().hex[:8]} Brokerage",
        appointed=True,
        street="1 Test Row",
        city="Testville",
        state="GA",
        postal_code="30001",
    )
    db.add(broker)
    db.flush()
    book.brokers.append(broker)
    return len(book.brokers) - 1


def tax_id() -> str:
    return f"00-{uuid.uuid4().int % 10**7:07d}"


# -- a hidden submission, in three ways --------------------------------------------------


@dataclass
class Case:
    file_id: uuid.UUID  # the reader's own submission
    # What only the hidden submission, a typed reason or the person who decided may say.
    secrets: tuple[str, ...]
    # The addresses the case reaches, each with what a manager reads of those there.
    shows: dict[str, tuple[str, ...]]


CLEARED_TODAY = "/clearance?tab=cleared_today&page_size=100"


def blocked_case(client: TestClient, db: Session, book: Book, reader: User) -> Case:
    """Another submission proceeds, by a person's choice."""
    token = uuid.uuid4().hex[:8]
    decider = person(db, book, RoleKey.UNDERWRITING_ASSISTANT)
    theirs = new_broker(db, book)
    insured = book.insured(_unique("Marlow Tile"), tax_id())
    hidden = book.submission(
        insured, broker=theirs, received=NOW - timedelta(days=2), stage=Stage.CLEARED
    )
    hidden.cleared_until = DAY + timedelta(days=30)
    mine = book.submission(insured)
    mine.assigned_underwriter_id = reader.id
    engine.run(db, mine, today=DAY)
    resolve(client, acting(client, decider), mine.id, "the_other_proceeds", f"BLOCK-{token}")
    assert mine.stage == Stage.BLOCKED
    broker = book.brokers[theirs]
    reason = f"BLOCK-{token}"
    file = f"/submissions/{mine.id}"
    return Case(
        mine.id,
        (
            hidden.reference,
            str(hidden.id),
            broker.name,
            str(broker.id),
            reason,
            decider.name,
            str(decider.id),
        ),
        {
            f"{file}/activity": (hidden.reference, broker.name, reason, decider.name),
            f"{file}/clearance": (hidden.reference, reason),
            f"{file}/events": (str(decider.id),),
        },
    )


def lapsed_case(client: TestClient, db: Session, book: Book, reader: User) -> Case:
    """A late reply while the hidden submission holds the insured, a letter recorded and
    rejected on it, and the reader's own letter replacing its broker, rescinded by a
    document filed on it."""
    token = uuid.uuid4().hex[:8]
    decider = person(db, book, RoleKey.UNDERWRITING_ASSISTANT)
    clerk = person(db, book, RoleKey.UNDERWRITING_ASSISTANT)
    theirs = new_broker(db, book)
    broker = book.brokers[theirs]
    insured = book.insured(_unique("Canal Tile"), tax_id())
    mine = book.submission(insured, received=NOW - timedelta(days=5), stage=Stage.CLEARED)
    mine.cleared_until = DAY - timedelta(days=1)
    mine.assigned_underwriter_id = reader.id
    hidden = book.submission(insured, broker=theirs, stage=Stage.CLEARED)
    hidden.cleared_until = DAY + timedelta(days=1)
    db.flush()
    window.on_reply(db, mine, DAY)

    decides, records = acting(client, decider), acting(client, clerk)
    theirs_letter = _letter_document(book, hidden, datetime(2026, 11, 17, 15, 0, tzinfo=UTC))
    answer = _record(
        client,
        decides,
        hidden,
        theirs_letter,
        signed_by=f"SIGNER-{token}",
        from_broker_id=str(book.brokers[0].id),
    )
    assert answer.status_code == 200, answer.text
    [letter] = letters_of(client, decides, hidden.id)
    answer = client.post(
        f"/api/submissions/{hidden.id}/clearance/letters/{letter['id']}/reject",
        headers=decides,
        json={"reason": f"REJECT-{token}"},
    )
    assert answer.status_code == 200, answer.text

    own = _letter_document(book, mine, datetime(2026, 11, 18, 15, 0, tzinfo=UTC))
    answer = _record(client, records, mine, own, from_broker_id=str(broker.id))
    assert answer.status_code == 200, answer.text
    [pending] = [x for x in letters_of(client, records, mine.id) if x["status"] == "pending"]
    rescinding = _letter_document(book, hidden, datetime(2026, 11, 19, 9, 0, tzinfo=UTC))
    rescinding.filename = f"HIDDEN-{token}.pdf"
    db.flush()
    answer = client.post(
        f"/api/submissions/{mine.id}/clearance/letters/{pending['id']}/rescind",
        headers=records,
        json={"document_id": str(rescinding.id), "received_on": "2026-11-19"},
    )
    assert answer.status_code == 200, answer.text
    signer, rejected, filed = f"SIGNER-{token}", f"REJECT-{token}", f"HIDDEN-{token}.pdf"
    file = f"/submissions/{mine.id}"
    return Case(
        mine.id,
        (
            hidden.reference,
            str(hidden.id),
            broker.name,
            str(broker.id),
            signer,
            rejected,
            filed,
            decider.name,
        ),
        {
            f"{file}/activity": (hidden.reference, str(hidden.id), broker.name, filed),
            f"{file}/clearance": (hidden.reference, broker.name, signer, rejected),
        },
    )


def cleared_case(client: TestClient, db: Session, book: Book, reader: User) -> Case:
    """One person carries on past the hidden submission; another clears without the
    minimum, marks a renewal of it, removes the mark and sets it again."""
    token = uuid.uuid4().hex[:8]
    decider = person(db, book, RoleKey.UNDERWRITING_ASSISTANT)
    clerk = person(db, book, RoleKey.UNDERWRITING_ASSISTANT)
    theirs = new_broker(db, book)
    insured = book.insured(_unique("Quill Freight"), tax_id(), address=False)
    hidden = book.submission(
        insured, broker=theirs, received=NOW - timedelta(days=30), stage=Stage.CLEARED
    )
    hidden.cleared_until = DAY + timedelta(days=30)
    mine = book.submission(insured)
    mine.assigned_underwriter_id = reader.id
    engine.run(db, mine, today=DAY)
    resolve(client, acting(client, decider), mine.id, "carry_on", f"CARRY-{token}")

    clears = acting(client, clerk)
    answer = client.post(
        f"/api/submissions/{mine.id}/clearance/clear-without-minimum",
        headers=clears,
        json={"reason": f"MINIMUM-{token}"},
    )
    assert answer.status_code == 200, answer.text
    for is_renewal, reason in ((True, "MARK"), (False, "UNMARK"), (True, "AGAIN")):
        body: dict[str, Any] = {"is_renewal": is_renewal, "reason": f"{reason}-{token}"}
        if is_renewal:
            body["renewal_of_submission_id"] = str(hidden.id)
        answer = client.put(f"/api/submissions/{mine.id}/renewal", headers=clears, json=body)
        assert answer.status_code == 200, answer.text
    broker = book.brokers[theirs]
    carried, minimum = f"CARRY-{token}", f"MINIMUM-{token}"
    marks = (f"MARK-{token}", f"UNMARK-{token}", f"AGAIN-{token}")
    file = f"/submissions/{mine.id}"
    return Case(
        mine.id,
        (
            hidden.reference,
            str(hidden.id),
            broker.name,
            str(broker.id),
            carried,
            minimum,
            *marks,
            decider.name,
            str(decider.id),
        ),
        {
            file: (str(hidden.id),),
            f"{file}/overview": (str(hidden.id),),
            f"{file}/activity": (hidden.reference, broker.name, carried, minimum, *marks),
            f"{file}/clearance": (hidden.reference, carried),
            f"{file}/renewal": (hidden.reference,),
            f"{file}/events": (str(decider.id),),
            CLEARED_TODAY: (minimum,),
        },
    )


CASES = {"blocked": blocked_case, "lapsed": lapsed_case, "cleared": cleared_case}


# -- everything they can read ----------------------------------------------------------

# Entries that in all three cases could only be about the hidden submission.
ABOUT_ANOTHER = {
    "clearance.reply_after_lapse",
    "clearance.flag_raised",
    "clearance.flag_resolved",
    "clearance.flag_withdrawn",
    "clearance.same_insured_matched",
    "clearance.same_insured_confirmed",
}

# The only address no role here is answered at: it answers only where an agent may be run
# on the file. Any other that never answers 200 would pass with its real answer unread.
NEVER_ANSWERS = "/submissions/{}/agent/review-scope"


def every_address(file_id: uuid.UUID) -> list[str]:
    """Each GET that takes only a submission, from the app's own routes, then the queues,
    their tabs and filters, the brief and the follow-ups."""
    taken = [
        path.removeprefix("/api").format(submission_id=file_id)
        for path, operations in app.openapi()["paths"].items()
        if "get" in operations
        and [p["name"] for p in operations["get"].get("parameters", []) if p["in"] == "path"]
        == ["submission_id"]
    ]
    queues = [
        f"/submissions{view}?tab={tab}&page_size=100{more}"
        for tab in QueueTab
        for view, more in (("", ""), ("/queue", "&anyone=true&include_filters=true"))
    ]
    clearance = [f"/clearance?tab={tab}&page_size=100" for tab in get_args(ClearanceTab)]
    return [
        *taken,
        *queues,
        "/submissions/tabs",
        "/submissions/filters",
        *clearance,
        "/clearance/waiting-count",
        "/brief",
        "/follow-ups",
    ]


@pytest.mark.parametrize("name", CASES)
def test_a_limited_person_receives_nothing_from_a_hidden_submission(
    name: str,
    client: TestClient,
    db: Session,
    book: Book,
    on_day: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    case = CASES[name](client, db, book, reader)
    db.flush()

    # There is something to withhold: a manager reads it at each of these addresses.
    manager = acting(client, seeded(db, "Constance"))
    for address, secrets in case.shows.items():
        response = client.get(f"/api{address}", headers=manager)
        assert response.status_code == 200, f"{address}: {response.text}"
        assert [s for s in secrets if s not in response.text] == [], address

    headers = through_gateway(client, monkeypatch, db, reader)
    leaks: list[str] = []
    answered: set[str] = set()
    # The event record is open to a pricing actuary and not to an underwriter.
    for role in (RoleKey.UNDERWRITER, RoleKey.PRICING_ACTUARY):
        give_role(db, reader, role)
        for address in every_address(case.file_id):
            response = client.get(f"/api{address}", headers=headers)
            assert response.status_code < 500, f"{address}: {response.text}"
            leaks += [f"{role}: {address}: {s}" for s in case.secrets if s in response.text]
            if response.status_code != 200:
                continue
            answered.add(address)
            if address.endswith("/activity"):
                leaks += [
                    f"{role}: {address}: {entry['action']} {entry['summary']!r}"
                    for entry in response.json()
                    if entry["action"] in ABOUT_ANOTHER
                    or entry["summary"] == "Clearance recorded"
                    or (
                        entry["action"] == "submission.renewal_marked"
                        and (entry["summary"], entry["details"]) != ("Marked as a renewal", {})
                    )
                ]
            if address.endswith("/events"):
                leaks += [
                    f"{role}: {address}: {event['kind']}"
                    for event in response.json()
                    if event["kind"].startswith("clearance_flag")
                ]
    assert leaks == []
    assert set(case.shows) - answered == set()
    assert set(every_address(case.file_id)) - answered == {NEVER_ANSWERS.format(case.file_id)}


# -- a block ---------------------------------------------------------------------------


def _block(
    client: TestClient, db: Session, book: Book, decides: Headers, way: str
) -> tuple[Submission, Submission]:
    """A submission blocked by a person in one of the four ways, and the one it lost to."""
    if way == "second_wholesaler":
        _, _, retail, _ = _wholesale(book)
        insured = book.insured(_unique("Tolland Ironworks"), tax_id())
        first = book.submission(insured, broker=5)
        mine = book.submission(insured, broker=6, received=NOW + timedelta(hours=1))
        first.retail_broker_id = mine.retail_broker_id = retail.id
        db.flush()
        engine.run(db, mine, today=DAY)
        resolve(client, decides, mine.id, "blocked_as_duplicate", "Same retailer")
        return mine, first
    insured = book.insured(_unique("Corriemoor Foods"), tax_id())
    first = book.submission(insured, received=NOW - timedelta(days=2))
    later = book.submission(insured, broker=0 if way == "duplicate" else 1)
    engine.run(db, later, today=DAY)
    if way == "this_one_proceeds":
        resolve(client, decides, later.id, way, "The later one was appointed")
        return first, later
    choice = "blocked_as_duplicate" if way == "duplicate" else way
    resolve(client, decides, later.id, choice, "Already on file")
    return later, first


def test_every_block_reads_the_same(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    decides = acting(client, person(db, book, RoleKey.UNDERWRITING_ASSISTANT))
    blocked: list[uuid.UUID] = []
    for way in ("duplicate", "second_wholesaler", "the_other_proceeds", "this_one_proceeds"):
        for other_opens in (False, True):
            mine, other = _block(client, db, book, decides, way)
            assert mine.stage == Stage.BLOCKED, way
            mine.assigned_underwriter_id = reader.id
            if other_opens:
                other.assigned_underwriter_id = reader.id
            blocked.append(mine.id)
    db.flush()

    def block_events(headers: Headers) -> list[tuple[str, str | None]]:
        return [
            (e["actor_type"], e["actor_user_id"])
            for file_id in blocked
            for e in read(client, headers, f"/submissions/{file_id}/events")
            if e["kind"] == "blocked"
        ]

    # A manager is told that a person made each block, so there is a name to leave out.
    told_manager = block_events(acting(client, seeded(db, "Constance")))
    assert [actor for actor, _ in told_manager] == ["person"] * len(blocked)

    headers = through_gateway(client, monkeypatch, db, reader)
    entries = []
    for file_id in blocked:
        [entry] = [
            e
            for e in activity_of(client, headers, file_id)
            if e["details"].get("to_stage") == "blocked"
        ]
        entries.append(
            {k: entry[k] for k in ("actor_type", "actor_name", "action", "summary", "details")}
        )
    assert entries == [
        {
            "actor_type": "system",
            "actor_name": "Clearance",
            "action": "submission.stage_changed",
            "summary": "Moved to blocked at clearance",
            "details": {"from_stage": "extracted", "to_stage": "blocked"},
        }
    ] * len(blocked)
    # The event record, which a pricing actuary reads, names nobody either.
    give_role(db, reader, RoleKey.PRICING_ACTUARY)
    assert block_events(headers) == [("system", None)] * len(blocked)


# -- a clearing ------------------------------------------------------------------------


def test_a_clearing_says_who_and_never_why(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    assistant = person(db, book, RoleKey.UNDERWRITING_ASSISTANT)
    decides = acting(client, assistant)

    # Cleared after a flag a person resolved, with nothing hidden from the reader.
    first, flagged = _pair(book, "competing_broker")
    resolve(client, decides, flagged.id, "carry_on", "Both brokers written to")
    # Cleared without the minimum.
    bare = book.submission(book.insured(_unique("Bare Orchard"), address=False))
    engine.run(db, bare, today=DAY)
    answer = client.post(
        f"/api/submissions/{bare.id}/clearance/clear-without-minimum",
        headers=decides,
        json={"reason": "Address to follow"},
    )
    assert answer.status_code == 200, answer.text
    # Cleared by the system, with nothing to flag.
    clean = book.submission(book.insured(_unique("Plain Mill")))
    engine.run(db, clean, today=DAY)
    for file in (first, flagged, bare, clean):
        file.assigned_underwriter_id = reader.id
    db.flush()
    files = (flagged.id, bare.id, clean.id)

    manager = acting(client, seeded(db, "Constance"))
    before = {f: activity_of(client, manager, f) for f in files}
    rows_before = cleared_today(client, manager)
    assert [rows_before[str(f)]["how"] for f in files] == [
        "1 flag resolved by a person",
        "without the minimum: Address to follow",
        "nothing to flag",
    ]

    headers = through_gateway(client, monkeypatch, db, reader)
    for file_id in files:
        entries = activity_of(client, headers, file_id)
        [was] = [e for e in before[file_id] if e["details"].get("to_stage") == "cleared"]
        [now] = [e for e in entries if e["details"].get("to_stage") == "cleared"]
        assert now == {
            **was,
            "summary": "Moved to cleared",
            "details": {"from_stage": "extracted", "to_stage": "cleared"},
        }
    [was] = [e for e in before[bare.id] if e["action"] == "clearance.cleared_without_minimum"]
    entries = activity_of(client, headers, bare.id)
    [now] = [e for e in entries if e["action"] == "clearance.cleared_without_minimum"]
    assert was["summary"] == ("Cleared without the minimum (no mailing address): Address to follow")
    assert now == {
        **was,
        "summary": "Cleared without the minimum (no mailing address)",
        "details": {"missing": ["mailing address"]},
    }
    assert now["actor_name"] == assistant.name

    rows = cleared_today(client, headers)
    for file_id in files:
        was_row, row = rows_before[str(file_id)], rows[str(file_id)]
        assert row["how"] is None
        assert (row["cleared_by"], row["cleared_at"]) == (
            was_row["cleared_by"],
            was_row["cleared_at"],
        )


# -- what stays ------------------------------------------------------------------------


def test_entries_about_submissions_they_can_open_stay(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    decides = acting(client, person(db, book, RoleKey.UNDERWRITING_ASSISTANT))
    opens: list[Submission] = []  # everything here is the reader's, unless said otherwise

    # A flag raised and then resolved.
    first, flagged = _pair(book, "competing_broker")
    resolve(client, decides, flagged.id, "carry_on", "Both brokers written to")
    # A flag withdrawn, its row gone, and a renewal mark that links to nothing.
    gone, kept = _pair(book, "competing_broker")
    gone.stage = Stage.WITHDRAWN
    engine.run(db, kept, today=DAY)
    assert kept.stage == Stage.CLEARED
    answer = client.put(
        f"/api/submissions/{kept.id}/renewal",
        headers=decides,
        json={"is_renewal": True, "reason": "Independent renewal"},
    )
    assert answer.status_code == 200, answer.text
    assert answer.json()["renewal_of_submission_id"] is None
    # A late reply while another broker holds the insured.
    insured = book.insured(_unique("Canal Tile"), tax_id())
    lapsed = book.submission(insured, received=NOW - timedelta(days=5), stage=Stage.CLEARED)
    lapsed.cleared_until = DAY - timedelta(days=1)
    holder = book.submission(insured, broker=1, stage=Stage.CLEARED)
    holder.cleared_until = DAY + timedelta(days=1)
    db.flush()
    window.on_reply(db, lapsed, DAY)
    # A renewal mark that names the earlier submission.
    policy, renewing = _renewal_pair(book)
    engine.run(db, renewing, today=DAY)
    assert renewing.renewal_of_submission_id == policy.id
    # Held as too early, then dated inside the window: the flag is withdrawn.
    early = book.submission(
        book.insured(_unique("Fennick Ropeworks")), effective=DAY + timedelta(days=120)
    )
    engine.run(db, early, today=DAY)
    early.effective_date = DAY + timedelta(days=30)
    engine.run(db, early, today=DAY)
    assert _open(db, early) == []

    # A near match: its address corrected, which rewrites the flag, then no longer alike.
    name, number = f"Ironvale Heating and Air {uuid.uuid4().hex[:6]}", tax_id()
    known = book.submission(book.insured(f"{name} Inc.", number), received=NOW - timedelta(days=30))
    similar = book.insured(f"{name.replace('Ironvale', 'Ironvail')} Inc", number)
    near = book.submission(similar, lines=("property",))
    engine.run(db, near, today=DAY)
    similar.street = "9 Corrected Road"
    engine.run(db, near, today=DAY)
    [flag] = _open(db, near)
    assert flag.basis["this"]["street"] == "9 Corrected Road"
    similar.legal_name, similar.tax_id = _unique("Bellmont Cartage"), tax_id()
    engine.run(db, near, today=DAY)
    assert _open(db, near) == []
    # The same insured, recorded by the system, and one a person confirmed.
    name, number = _unique("Mossbank Rentals"), tax_id()
    twin = book.submission(book.insured(name, number), received=NOW - timedelta(days=30))
    matched = book.submission(book.insured(name, number))
    engine.run(db, matched, today=DAY)
    name, number = f"Ashcombe Looms {uuid.uuid4().hex[:6]}", tax_id()
    original = book.submission(
        book.insured(f"{name} Holdings Inc.", number), received=NOW - timedelta(days=30)
    )
    confirmed = book.submission(book.insured(f"{name} Holding Inc", number))
    engine.run(db, confirmed, today=DAY)
    resolve(client, decides, confirmed.id, "same_insured", "Same tax ID")

    # A letter on the newer broker's submission, read from the one whose broker it replaces.
    insured = book.insured(_unique("Larchmere Mills"), tax_id())
    replaced = book.submission(insured, received=NOW - timedelta(days=2))
    newer = book.submission(insured, broker=1)
    engine.run(db, replaced, today=DAY)
    engine.run(db, newer, today=DAY)
    document = _letter_document(book, newer, datetime(2026, 11, 16, 15, 0, tzinfo=UTC))
    answer = _record(client, decides, newer, document, from_broker_id=str(book.brokers[0].id))
    assert answer.status_code == 200, answer.text

    opens += [first, flagged, gone, kept, lapsed, holder, policy, renewing, early, known, near]
    opens += [twin, matched, original, confirmed, replaced, newer]

    # Left out: the flag names a submission the reader can open, but rests on the
    # incumbent's policy, which they cannot.
    insured, hidden_policy = _expiring(book)
    open_first = book.submission(insured, received=NOW - timedelta(days=1))
    against = book.submission(insured, broker=1)
    engine.run(db, against, today=DAY)
    assert len(_open(db, against)) == 2
    # Left out: the same insured matched, asked about and confirmed against hidden ones.
    name, number = _unique("Hollin Glass"), tax_id()
    book.submission(book.insured(name, number), received=NOW - timedelta(days=30))
    hidden_match = book.submission(book.insured(name, number))
    engine.run(db, hidden_match, today=DAY)
    name, number = f"Pardew Cold Store {uuid.uuid4().hex[:6]}", tax_id()
    book.submission(
        book.insured(f"{name} Holdings Inc.", number), received=NOW - timedelta(days=30)
    )
    hidden_confirmed = book.submission(book.insured(f"{name} Holding Inc", number))
    engine.run(db, hidden_confirmed, today=DAY)
    resolve(client, decides, hidden_confirmed.id, "same_insured", "Same tax ID")
    opens += [open_first, against, hidden_match, hidden_confirmed]

    for file in opens:
        file.assigned_underwriter_id = reader.id
    # Left out: an entry of a kind not yet known.
    activity.record(
        db,
        organisation_id=book.org.id,
        action="clearance.not_yet_known",
        subject_type="submission",
        subject_id=kept.id,
        submission_id=kept.id,
        summary="Something new about another file",
        actor_type=ActorType.SYSTEM,
        actor_label="clearance",
    )
    db.flush()

    manager = acting(client, seeded(db, "Constance"))
    stays = (flagged, kept, lapsed, renewing, early, near, matched, confirmed)
    before = {f.id: told(activity_of(client, manager, f.id)) for f in stays}
    assert {action for entries in before.values() for action, _, _ in entries} == {
        "clearance.flag_raised",
        "clearance.flag_resolved",
        "clearance.flag_withdrawn",
        "clearance.not_yet_known",
        "clearance.reply_after_lapse",
        "clearance.same_insured_confirmed",
        "clearance.same_insured_matched",
        "submission.renewal_marked",
    }
    left_out = (against.id, hidden_match.id, hidden_confirmed.id)
    for file_id in left_out:
        assert told(activity_of(client, manager, file_id)), file_id

    headers = through_gateway(client, monkeypatch, db, reader)
    for file_id, entries in before.items():
        assert told(activity_of(client, headers, file_id)) == [
            (action, "Marked as a renewal", {})
            if action == "submission.renewal_marked"
            else (action, summary, details)
            for action, summary, details in entries
            if action != "clearance.not_yet_known"
        ], file_id
    mark: tuple[str, str, Any] = ("submission.renewal_marked", "Marked as a renewal", {})
    for file_id in left_out:
        entries = activity_of(client, headers, file_id)
        assert [entry for entry in told(entries) if entry != mark] == [], file_id
        assert hidden_policy.reference not in str(entries)
    for file_id in (replaced.id, newer.id):
        [letter] = letters_of(client, headers, file_id)
        assert letter["from_broker"] == book.brokers[0].name


# -- what a manager reads, and what is stored ----------------------------------------------


def _stored(db: Session) -> list[list[str]]:
    """Every stored row a read could touch, taken from the tables so no limit applies."""
    models = (ActivityEvent, Event, BrokerOfRecordLetter, ClearanceFinding, Submission)
    return [
        sorted(str(tuple(row)) for row in db.execute(select(model.__table__))) for model in models
    ]


def test_a_manager_reads_everything_and_the_log_is_unchanged(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    cases = [build(client, db, book, reader) for build in CASES.values()]
    db.flush()
    names = dict(db.execute(select(User.__table__.c.id, User.__table__.c.name)).all())
    brokers = dict(db.execute(select(Broker.__table__.c.id, Broker.__table__.c.name)).all())
    stored = _stored(db)
    log = ActivityEvent.__table__
    events = Event.__table__
    letters = BrokerOfRecordLetter.__table__

    manager = through_gateway(client, monkeypatch, db, seeded(db, "Constance"))
    for case in cases:
        entries = activity_of(client, manager, case.file_id)
        rows = db.execute(select(log).where(log.c.submission_id == case.file_id)).all()
        assert {(e["id"], e["summary"], str(e["details"]), e["actor_name"]) for e in entries} == {
            (str(r.id), r.summary, str(r.details), names.get(r.actor_user_id, r.actor_label))
            for r in rows
        }
        made = db.execute(select(events).where(events.c.submission_id == case.file_id)).all()
        assert sorted(
            (e["id"], e["actor_user_id"] or "")
            for e in read(client, manager, f"/submissions/{case.file_id}/events")
        ) == sorted((str(r.id), str(r.actor_user_id or "")) for r in made)
        file = read(client, manager, f"/submissions/{case.file_id}")
        own = db.execute(
            select(Submission.__table__).where(Submission.__table__.c.id == case.file_id)
        ).one()
        renewed = own.renewal_of_submission_id
        assert file["renewal_of_submission_id"] == (str(renewed) if renewed else None)
        sent = letters_of(client, manager, case.file_id)
        kept = {str(r.id): r for r in db.execute(select(letters))}
        for letter in sent:
            row = kept[letter["id"]]
            assert (letter["from_broker"], letter["signed_by"], letter["status_reason"]) == (
                brokers.get(row.from_broker_id),
                row.signed_by,
                row.status_reason,
            )
    assert len(letters_of(client, manager, cases[1].file_id)) == 2
    how = cleared_today(client, manager)[str(cases[2].file_id)]["how"]
    assert how.startswith("without the minimum: MINIMUM-")

    headers = through_gateway(client, monkeypatch, db, reader)
    for role in (RoleKey.UNDERWRITER, RoleKey.PRICING_ACTUARY):
        give_role(db, reader, role)
        for case in cases:
            for suffix in ("", "/overview", "/activity", "/clearance", "/renewal"):
                read(client, headers, f"/submissions/{case.file_id}{suffix}")
        cleared_today(client, headers)
    for case in cases:
        read(client, headers, f"/submissions/{case.file_id}/events")
    assert _stored(db) == stored


# -- what does not change --------------------------------------------------------------


def test_choices_and_counts_do_not_change(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    decides = acting(client, person(db, book, RoleKey.UNDERWRITING_ASSISTANT))
    insured, policy = _expiring(book)
    holder = book.submission(
        insured, broker=2, received=NOW - timedelta(days=3), stage=Stage.CLEARED
    )
    holder.cleared_until = DAY + timedelta(days=30)
    mine = book.submission(insured, broker=1)
    policy.assigned_underwriter_id = mine.assigned_underwriter_id = reader.id
    engine.run(db, mine, today=DAY)
    assert len(_open(db, mine)) == 2
    # The new broker's letter, recorded on a second file of theirs that the reader cannot
    # open: the choice on the reader's own file waits for it all the same.
    later = book.submission(insured, broker=1, received=NOW + timedelta(hours=1))
    document = _letter_document(book, later, datetime(2026, 11, 18, 15, 0, tzinfo=UTC))
    answer = _record(client, decides, later, document, from_broker_id=str(book.brokers[0].id))
    assert answer.status_code == 200, answer.text
    db.flush()
    pending = f"A broker of record letter for {book.brokers[1].name} is pending"

    headers = through_gateway(client, monkeypatch, db, reader)
    found = read(client, headers, f"/submissions/{mine.id}/clearance")["findings"]
    [shown] = [f for f in found if f["other"]]
    [masked] = [f for f in found if not f["other"]]
    assert shown["finding"]["other_submission_id"] == str(policy.id)
    assert [(c["resolution"], c["allowed"], c["waits_for"]) for c in shown["choices"]] == [
        ("the_other_proceeds", True, None),
        (
            "this_one_proceeds",
            False,
            f"{pending}: it takes effect on Nov 25, 2026 unless rescinded",
        ),
        ("carry_on", True, None),
    ]
    assert masked["why"] == "A possible conflict with another file"
    assert (masked["choices"], masked["can_resolve"], masked["other"]) == ([], False, None)
    page = read(client, headers, "/clearance?tab=waiting")
    assert {tab["key"]: tab["count"] for tab in page["tabs"]} == {
        "waiting": 2,
        "not_qualifying": 0,
        "too_early": 0,
        "escalated": 0,
        "sanctions": 0,
        "resolved": 0,
        "cleared_today": 0,
    }
    assert len(page["items"]) == 2
    assert read(client, headers, "/clearance/waiting-count") == 2


# -- searching -------------------------------------------------------------------------


def _near_match(db: Session, book: Book, reader: User) -> tuple[Submission, Submission]:
    """The reader's submission, flagged against a hidden one of an insured with the same
    tax ID and a name one letter apart."""
    token, number = uuid.uuid4().hex[:6], tax_id()
    theirs = new_broker(db, book)
    hidden = book.submission(
        book.insured(f"Ironvale Heating {token} Inc.", number),
        broker=theirs,
        received=NOW - timedelta(days=30),
    )
    mine = book.submission(book.insured(f"Ironvail Heating {token} Inc", number))
    mine.assigned_underwriter_id = reader.id
    engine.run(db, mine, today=DAY)
    db.flush()
    return mine, hidden


def test_a_search_says_nothing_about_a_hidden_submission(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    waiting, resolved = _near_match(db, book, reader), _near_match(db, book, reader)
    manager = acting(client, seeded(db, "Constance"))
    resolve(client, manager, resolved[0].id, "same_insured", "Same tax ID")

    def searched(headers: Headers, tab: str, q: str) -> tuple[Any, Any]:
        page = read(client, headers, f"/clearance?tab={tab}&page_size=100&q={quote(q)}")
        return page["items"], {t["key"]: t["count"] for t in page["tabs"]}

    def rows_of(headers: Headers, tab: str, q: str) -> set[str]:
        return {row["submission"]["id"] for row in searched(headers, tab, q)[0]}

    pairs = {"waiting": waiting, "resolved": resolved}
    # A manager finds each flag by either side.
    for tab, (mine, hidden) in pairs.items():
        for q in (mine.reference, hidden.reference, hidden.insured.legal_name):
            assert str(mine.id) in rows_of(manager, tab, q), (tab, q)
    manager_reads = {
        (tab, q): searched(manager, tab, q)
        for tab, pair in pairs.items()
        for q in (pair[1].reference, pair[1].insured.legal_name)
    }

    headers = through_gateway(client, monkeypatch, db, reader)
    own = [mine.reference for mine, _ in pairs.values()]
    nothing = {tab: searched(headers, tab, "zz-matches-nothing") for tab in get_args(ClearanceTab)}
    assert all(not rows for rows, _ in nothing.values())
    for _, hidden in pairs.values():
        # As much of the reference as tells it apart from the reader's own.
        start = next(
            hidden.reference[:n]
            for n in range(1, len(hidden.reference) + 1)
            if not any(r.startswith(hidden.reference[:n]) for r in own)
        )
        broker = db.get_one(Broker, hidden.broker_id)
        secrets = (
            start,
            hidden.reference,
            hidden.insured.legal_name,
            "Ironvale",
            broker.name,
            str(hidden.id),
            str(broker.id),
        )
        for tab in get_args(ClearanceTab):
            for secret in secrets:
                assert searched(headers, tab, secret) == nothing[tab], (tab, secret)
    # Their own is still found, by reference and by their insured's name.
    for tab, (mine, _) in pairs.items():
        for q in (mine.reference, mine.insured.legal_name, "Ironvail"):
            assert str(mine.id) in rows_of(headers, tab, q), (tab, q)
    # A manager's search is as it was.
    manager = through_gateway(client, monkeypatch, db, seeded(db, "Constance"))
    for (tab, q), before in manager_reads.items():
        assert searched(manager, tab, q) == before, (tab, q)


# -- a reference given out again -------------------------------------------------------


def _opened_by_email(db: Session, book: Book, submission: Submission) -> InboundEmail:
    """The stored email that opened the submission, for the delete route to remove."""
    key = f"{book.org.id}/inbound/{uuid.uuid4()}.eml"
    storage.get_store().put(key, b"x", "message/rfc822")
    email = InboundEmail(
        organisation_id=book.org.id,
        storage_key=key,
        sha256=uuid.uuid4().hex * 2,
        sender="broker@brokers.example",
        recipient="submissions@carrier.example",
        subject="New submission",
        body="",
        source="upload",
        size_bytes=1,
        kind="new_submission",
        received_at=submission.received_at,
        status="processed",
        attention=[],
    )
    db.add(email)
    db.flush()
    db.add(
        EmailSubmission(
            organisation_id=book.org.id,
            inbound_email_id=email.id,
            submission_id=submission.id,
            role="origin",
        )
    )
    db.flush()
    db.refresh(email)
    return email


def test_an_old_entry_stays_hidden_when_its_reference_is_given_out_again(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    theirs = new_broker(db, book)
    insured = book.insured(_unique("Marlow Tile"), tax_id())
    mine = book.submission(insured)
    mine.reference = next_reference(db, book.org.id, NOW.year)
    mine.assigned_underwriter_id = reader.id
    db.flush()
    # Numbered after the reader's, received before it, so the flag goes on the reader's.
    hidden = book.submission(insured, broker=theirs, received=NOW - timedelta(days=2))
    reference = hidden.reference = next_reference(db, book.org.id, NOW.year)
    email = _opened_by_email(db, book, hidden)
    engine.run(db, mine, today=DAY)
    assert len(_open(db, mine)) == 1

    manager = acting(client, seeded(db, "Constance"))
    answer = client.post(
        f"/api/submissions/{hidden.id}/withdraw", headers=manager, json={"reason": "Withdrawn"}
    )
    assert answer.status_code == 200, answer.text
    engine.run(db, mine, today=DAY)
    assert _open(db, mine) == []
    answer = client.post(
        f"/api/intake/emails/{email.id}/delete", headers=manager, json={"reason": "Wrong email"}
    )
    assert answer.status_code == 200, answer.text
    db.expire_all()
    # The number is free again, and the next submission, of the same broker, takes it.
    later = book.submission(book.insured(_unique("Unrelated Orchard"), tax_id()), broker=theirs)
    later.reference = next_reference(db, book.org.id, NOW.year)
    assert later.reference == reference
    # Taken in after those entries: inside one test transaction every row is given the
    # same time, so it is set here.
    later.created_at = datetime.now(UTC)
    later.assigned_underwriter_id = reader.id
    db.flush()

    def about_flags() -> list[str]:
        return [
            e["action"]
            for e in activity_of(client, manager, mine.id)
            if e["action"].startswith("clearance.flag_")
        ]

    assert sorted(about_flags()) == ["clearance.flag_raised", "clearance.flag_withdrawn"]
    broker = book.brokers[theirs].name
    headers = through_gateway(client, monkeypatch, db, reader)
    assert client.get(f"/api/submissions/{later.id}", headers=headers).status_code == 200
    entries = activity_of(client, headers, mine.id)
    assert [e["action"] for e in entries if e["action"].startswith("clearance.flag_")] == []
    assert broker not in str(entries)
    give_role(db, reader, RoleKey.PRICING_ACTUARY)
    events = read(client, headers, f"/submissions/{mine.id}/events")
    assert [e["kind"] for e in events if e["kind"].startswith("clearance_flag")] == []


def test_an_entry_naming_a_policy_taken_in_after_it_is_not_sent(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    insured, policy = _expiring(book)
    other = book.submission(insured, received=NOW - timedelta(days=1))
    mine = book.submission(insured, broker=1)
    engine.run(db, mine, today=DAY)
    for file in (policy, other, mine):
        file.assigned_underwriter_id = reader.id
    db.flush()

    def resting_on_the_policy() -> list[str]:
        return [
            e["action"]
            for e in activity_of(client, headers, mine.id)
            if (e["details"].get("basis") or {}).get("incumbent_policy") == policy.reference
        ]

    headers = through_gateway(client, monkeypatch, db, reader)
    assert resting_on_the_policy()
    # An incumbent is bound and cannot be deleted through the app; a later submission
    # holding its number is made by hand.
    policy.created_at = datetime.now(UTC)
    db.flush()
    assert resting_on_the_policy() == []


# -- a renewal mark ----------------------------------------------------------------------


def test_a_renewal_mark_reads_the_same_whatever_it_names(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    marks = acting(client, person(db, book, RoleKey.UNDERWRITING_ASSISTANT))

    def mark(file: Submission, is_renewal: bool, reason: str, of: Submission | None = None) -> None:
        body: dict[str, Any] = {"is_renewal": is_renewal, "reason": reason}
        if of is not None:
            body["renewal_of_submission_id"] = str(of.id)
        answer = client.put(f"/api/submissions/{file.id}/renewal", headers=marks, json=body)
        assert answer.status_code == 200, answer.text

    # Never named: there is no earlier submission to renew.
    unnamed = book.submission(book.insured(_unique("Pellow Marine")))
    engine.run(db, unnamed, today=DAY)
    mark(unnamed, True, "Renews SUB-2025-00001 from Zyxwell")
    # Named by the system and then by a person: one the reader can open, one they cannot.
    renewing = []
    for _ in range(2):
        policy, file = _renewal_pair(book)
        engine.run(db, file, today=DAY)
        assert file.renewal_of_submission_id == policy.id
        mark(file, False, "Not the same risk")
        mark(file, True, f"It renews {policy.reference} after all", policy)
        renewing.append((policy, file))
    opened = renewing[0][0]
    for file in (opened, unnamed, renewing[0][1], renewing[1][1]):
        file.assigned_underwriter_id = reader.id
    db.flush()
    files = (unnamed, renewing[0][1], renewing[1][1])

    def marked(headers: Headers, file: Submission) -> list[dict[str, Any]]:
        return [
            entry
            for entry in activity_of(client, headers, file.id)
            if entry["action"] == "submission.renewal_marked"
        ]

    before = {f.id: marked(marks, f) for f in files}
    assert [len(before[f.id]) for f in files] == [1, 2, 2]
    headers = through_gateway(client, monkeypatch, db, reader)
    for file in files:
        assert marked(headers, file) == [
            {**entry, "summary": "Marked as a renewal", "details": {}} for entry in before[file.id]
        ]


def test_a_record_that_does_not_show_what_it_is_about_is_not_sent(
    client: TestClient, db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    insured = book.insured(_unique("Sorrel Dairy"), tax_id())
    mine = book.submission(insured)
    mine.assigned_underwriter_id = reader.id

    def entry(action: str, words: str, details: dict[str, Any]) -> None:
        activity.record(
            db,
            organisation_id=book.org.id,
            action=action,
            subject_type="submission",
            subject_id=mine.id,
            submission_id=mine.id,
            summary=words,
            actor_type=ActorType.SYSTEM,
            actor_label="Clearance",
            details=details,
        )

    # One that does show it, a submission the reader can open: it is sent.
    entry("clearance.reply_after_lapse", "Shown", {"held_by": str(mine.id)})
    competing = {"kind": "competing_broker", "basis": {}}
    entry("clearance.reply_after_lapse", "No holder", {})
    entry("clearance.same_insured_matched", "No insured", {"basis": {}})
    entry("clearance.flag_raised", "Nothing named", competing)
    entry("clearance.flag_resolved", "The flag is gone", {"finding_id": str(uuid.uuid4())})
    entry("clearance.flag_resolved", "No flag named", {})
    entry("clearance.an_action_added_later", "Not known", {})
    # A flag's record that points to no entry, and a letter recorded on no submission.
    db.add(
        Event(
            organisation_id=book.org.id,
            submission_id=mine.id,
            kind=EventKind.CLEARANCE_FLAG_OPENED,
            actor_type=EventActor.SYSTEM,
            subject_type="submission",
            subject_id=mine.id,
            measures={"finding_kind": "competing_broker"},
        )
    )
    db.add(
        BrokerOfRecordLetter(
            organisation_id=book.org.id,
            insured_id=insured.id,
            from_broker_id=book.brokers[0].id,
            to_broker_id=book.brokers[1].id,
            lines=[],
            on_letterhead=True,
            received_at=NOW,
            effective_on=DAY,
            status=LetterStatus.PENDING,
            recorded_by_user_id=reader.id,
        )
    )
    db.flush()

    def flag_records(headers: Headers) -> list[str]:
        events = read(client, headers, f"/submissions/{mine.id}/events")
        return [e["kind"] for e in events if e["kind"].startswith("clearance_flag")]

    manager = acting(client, seeded(db, "Constance"))
    assert len(told(activity_of(client, manager, mine.id))) == 7
    assert len(flag_records(manager)) == 4
    assert len(letters_of(client, manager, mine.id)) == 1

    headers = through_gateway(client, monkeypatch, db, reader)
    assert [words for _, words, _ in told(activity_of(client, headers, mine.id))] == ["Shown"]
    assert letters_of(client, headers, mine.id) == []
    give_role(db, reader, RoleKey.PRICING_ACTUARY)
    assert flag_records(headers) == []
