"""The depth hand-off: the indication (DP2), a time on an outcome (DP3),
premiums by line (D2), the record of what was known at the quote (DP14), the outcome
import (DP8), the quote with no outcome in the brief (DP9), and the seed's history landed
through the import."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app import clock
from app.enums import ConfigKind, ImportStatus, Line, OutcomeKind, OutcomeSource, RoleKey, Stage
from app.handoff import endorsements, imports, no_outcome, outcomes, snapshot
from app.models import (
    ActivityEvent,
    Brief,
    Draft,
    Event,
    Organisation,
    Outcome,
    OutcomeImport,
    OutcomeLinePremium,
    QuoteSnapshot,
    Submission,
    User,
)
from app.portfolio import filters
from app.rules.loader import current_version
from app.tick import brief
from app.triage import hit_ratio
from app.workflow import handoff as actions
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]
APP = Path(__file__).resolve().parents[1] / "app"


def _today(db: Session, submission: Submission) -> date:
    return clock.today(db, submission.organisation_id)


def _hand_off(db: Session, submission: Submission, underwriter: User) -> Submission:
    """Hand it off as its underwriter, Priya, whose file it is (depth contract section 11)."""
    priya = db.scalar(select(User).where(User.email.startswith("priya.")))
    assert priya is not None
    submission.assigned_underwriter_id = priya.id
    endorsements.recommend_on_review(db, submission)
    actions.hand_off(db, submission, underwriter)
    db.flush()
    assert submission.stage == Stage.READY_FOR_RATING
    return submission


def _in_review(db: Session, skip: int = 0) -> Submission:
    return db.scalars(
        select(Submission)
        .where(Submission.reference.startswith("SUB-"), Submission.stage == Stage.IN_REVIEW)
        .order_by(Submission.reference)
        .offset(skip)
        .limit(1)
    ).one()


@pytest.fixture
def underwriter(person: Callable[[RoleKey], User]) -> User:
    return person(RoleKey.UNDERWRITER)


@pytest.fixture
def ready(db: Session, underwriter: User) -> Submission:
    """A seeded submission in review, handed off: ready for rating with no outcome."""
    return _hand_off(db, _in_review(db), underwriter)


def _record(
    client: TestClient, headers: dict[str, str], submission: Submission, **body: Any
) -> Any:
    body.setdefault("occurred_on", date.today().isoformat())
    return client.post(f"/api/submissions/{submission.id}/outcomes", headers=headers, json=body)


def _handoff(client: TestClient, headers: dict[str, str], submission: Submission) -> Any:
    return client.get(f"/api/submissions/{submission.id}/handoff", headers=headers).json()


# -- the indication (DP2) ----------------------------------------------------------------


def test_an_indication_leaves_it_open_is_not_a_quote_and_comes_once(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    org, as_of = ready.organisation_id, _today(db, ready)
    quotes_before = hit_ratio.book(db, org, as_of + timedelta(days=1)).quotes
    response = _record(client, headers, ready, kind="indicated", premium="18450.00")
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "ready_for_rating"
    (indicated,) = outcomes.of(db, ready)
    assert indicated.kind == OutcomeKind.INDICATED and indicated.premium == Decimal("18450.00")
    # Not a quote: not in the hit ratio, not in the queue's quoted filter.
    assert hit_ratio.book(db, org, as_of + timedelta(days=1)).quotes == quotes_before
    quoted = db.scalar(
        select(func.count())
        .select_from(Submission)
        .where(Submission.id == ready.id, filters.outcome_condition(OutcomeKind.QUOTED))
    )
    assert quoted == 0
    # One only, and the figure is required.
    assert _record(client, headers, ready, kind="indicated", premium="1").status_code == 422
    # Its event is `indicated`, and it ends nothing.
    kinds = db.scalars(select(Event.kind).where(Event.submission_id == ready.id)).all()
    assert "indicated" in kinds
    # The quote may follow, not before the indication's date.
    before = (date.today() - timedelta(days=2)).isoformat()
    assert _record(client, headers, ready, kind="quoted", occurred_on=before).status_code == 422
    assert _record(client, headers, ready, kind="quoted").status_code == 200
    assert [o.kind for o in outcomes.of(db, ready)] == [OutcomeKind.INDICATED, OutcomeKind.QUOTED]


def test_an_indication_needs_its_figure_and_cannot_follow_a_quote(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    response = _record(client, headers, ready, kind="indicated")
    assert response.status_code == 422 and "figure" in response.json()["detail"]
    assert _record(client, headers, ready, kind="quoted").status_code == 200
    response = _record(client, headers, ready, kind="indicated", premium="100")
    assert response.status_code == 422 and "before the quote" in response.json()["detail"]


def test_no_rule_and_no_score_reads_an_indication() -> None:
    """The figure is read by no rule and no score (DP2): the rule catalogue names no
    outcome field, and the score and rule code never name the kind."""
    from app.rules.catalogue import FIELDS

    for f in FIELDS:
        assert "indicat" not in f.key and "outcome" not in f.key, f.key
    readers = [*sorted((APP / "rules").glob("*.py")), APP / "triage" / "score.py"]
    for path in readers:
        text = path.read_text()
        assert "INDICATED" not in text and '"indicated"' not in text, path.name


def test_the_indication_draft_is_code_around_the_typed_figure(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    url = f"/api/submissions/{ready.id}/drafts"
    listed = client.get(url, headers=headers).json()
    assert "indication" in [t["value"] for t in listed["templates"]]
    assert client.post(url, headers=headers, json={"template": "indication"}).status_code == 422
    response = client.post(
        url, headers=headers, json={"template": "indication", "figure": "18450.5"}
    )
    assert response.status_code == 201, response.text
    draft = next(d for d in response.json()["drafts"] if d["template"] == "indication")
    assert "18,450.5" in draft["body"] and ready.insured.legal_name in draft["body"]
    assert draft["written_by"] == "code"
    # The workbench puts no figure of its own into it: the only figure is the typed one.
    held = db.get_one(Draft, draft["id"])
    assert held.template == "indication"
    copied = client.post(f"{url}/{draft['id']}/copy", headers=headers)
    assert copied.status_code == 200
    assert db.get_one(Draft, draft["id"]).copied_at is not None
    # The figure stays in the draft: the log does not carry it.
    logged = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.subject_id == held.id, ActivityEvent.action == "draft.written"
        )
    ).all()
    assert logged and all("18450" not in str(e.details) + e.summary for e in logged)


def test_the_indication_is_not_offered_before_the_hand_off(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _in_review(db)
    headers = sign_in("priya")
    url = f"/api/submissions/{submission.id}/drafts"
    listed = client.get(url, headers=headers).json()
    assert "indication" not in [t["value"] for t in listed["templates"]]
    response = client.post(url, headers=headers, json={"template": "indication", "figure": "10"})
    assert response.status_code == 422


# -- a time, and premiums by line (DP3, D2) ----------------------------------------------


def test_a_quote_keeps_its_time_and_each_lines_premium_as_entered(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    first, *rest = ready.lines
    response = _record(
        client,
        headers,
        ready,
        kind="quoted",
        occurred_at="14:30",
        premium="20000.00",
        line_premiums={first: "12000.10"},
    )
    assert response.status_code == 200, response.text
    (quoted,) = outcomes.of(db, ready)
    assert quoted.occurred_at == time(14, 30)
    rows = db.scalars(
        select(OutcomeLinePremium).where(OutcomeLinePremium.outcome_id == quoted.id)
    ).all()
    assert [(r.line, r.premium, r.source) for r in rows] == [
        (first, Decimal("12000.10"), OutcomeSource.PERSON)
    ]
    shown = _handoff(client, headers, ready)["outcomes"][0]
    assert shown["occurred_at"] == "14:30:00"
    assert shown["line_premiums"][0]["premium"] == "12000.10"
    # The lines without one are unknown and counted; nothing is summed or split.
    assert shown["lines_unknown"] == len(rest)
    assert shown["premium"] == "20000.00"
    # The event takes the outcome's time.
    event = db.scalar(select(Event).where(Event.submission_id == ready.id, Event.kind == "quoted"))
    zone = clock.zone(db, ready.organisation_id)  # the time typed is the organisation's
    assert event is not None and event.occurred_at.astimezone(zone).time() == time(14, 30)


def test_a_line_premium_goes_only_on_a_line_of_the_submission_and_with_a_quote_or_bind(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    other = next(line for line in Line if line.value not in ready.lines)
    response = _record(client, headers, ready, kind="quoted", line_premiums={other.value: "10"})
    assert response.status_code == 422
    response = _record(
        client, headers, ready, kind="withdrawn", line_premiums={ready.lines[0]: "10"}
    )
    assert response.status_code == 422
    assert outcomes.of(db, ready) == []


def test_the_system_of_record_replaces_a_line_premium_and_the_log_keeps_both(
    db: Session, ready: Submission, underwriter: User
) -> None:
    line = Line(ready.lines[0])
    (quoted,) = outcomes.record(
        db,
        ready,
        underwriter,
        kind=OutcomeKind.QUOTED,
        occurred_on=_today(db, ready),
        line_premiums={line: Decimal("100.00")},
    )
    origin = outcomes.Origin(OutcomeSource.IMPORT)
    # A figure from an import does not replace one already held.
    assert (
        outcomes.report_line_premium(
            db, ready, quoted, line, Decimal("90"), origin, quoted.occurred_on
        )
        == "kept"
    )
    system = outcomes.Origin(OutcomeSource.SYSTEM_OF_RECORD)
    done = outcomes.report_line_premium(
        db, ready, quoted, line, Decimal("110.00"), system, quoted.occurred_on
    )
    assert done == "replaced"
    (row,) = db.scalars(
        select(OutcomeLinePremium).where(OutcomeLinePremium.outcome_id == quoted.id)
    ).all()
    assert row.premium == Decimal("110.00") and row.source == OutcomeSource.SYSTEM_OF_RECORD
    logged = db.scalar(
        select(ActivityEvent).where(
            ActivityEvent.subject_id == quoted.id,
            ActivityEvent.action == "outcome.line_premium_replaced",
        )
    )
    assert logged is not None
    assert logged.details["was"] == "100.00" and logged.details["now"] == "110.00"
    assert logged.details["was_source"] == "person"
    # No total is formed anywhere: the outcome's own premium is untouched.
    assert quoted.premium is None


# -- the record at the quote (DP14) ------------------------------------------------------


def test_the_snapshot_holds_the_versions_in_force_and_is_not_rewritten(
    db: Session, ready: Submission, underwriter: User
) -> None:
    (quoted,) = outcomes.record(
        db, ready, underwriter, kind=OutcomeKind.QUOTED, occurred_on=_today(db, ready)
    )
    taken = snapshot.of(db, ready)
    assert taken is not None and taken.outcome_id == quoted.id and not taken.reconstructed
    appetite = current_version(db, ready.organisation_id, ConfigKind.APPETITE_RULES)
    assert appetite is not None
    assert taken.known["versions"]["appetite_rules"]["id"] == str(appetite.id)
    assert taken.known["broker"]["name"] == ready.broker.name

    # No premium: neither a premium's key nor the weights a line's expiring premium gives.
    def keys(value: Any) -> set[str]:
        if isinstance(value, dict):
            return {str(k) for k in value} | {k for v in value.values() for k in keys(v)}
        if isinstance(value, list):
            return {k for v in value for k in keys(v)}
        return set()

    assert not {k for k in keys(taken.known) if "premium" in k.lower()}
    factors = taken.known["score"]["factors"]
    rows = [*factors.get("lines", []), *(factors.get("tier") or {}).get("lines", [])]
    assert rows and not any("weight" in row for row in rows)
    before = dict(taken.known)
    ready.effective_date = (ready.effective_date or _today(db, ready)) + timedelta(days=30)
    db.flush()
    assert snapshot.take(db, ready, quoted, reconstructed=True).known == before
    db.refresh(taken)
    assert taken.known == before and not taken.reconstructed


# -- the outcome import (DP8) ------------------------------------------------------------


def _csv(*rows: dict[str, Any]) -> bytes:
    return imports.csv_of(list(rows))


def _load(client: TestClient, headers: dict[str, str], content: bytes, name: str = "o.csv") -> Any:
    return client.post(
        "/api/outcome-imports", headers=headers, files={"file": (name, content, "text/csv")}
    )


def test_an_import_lands_a_matched_row_and_keeps_the_others_for_a_person(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission, underwriter: User
) -> None:
    other = _hand_off(db, _in_review(db, skip=1), underwriter)
    # Two submissions with the same insured and date: a row by name matches both.
    twin = _in_review(db, skip=2)
    twin.insured_id = other.insured_id
    twin.effective_date = other.effective_date
    db.flush()
    db.refresh(twin)
    day = (_today(db, ready) - timedelta(days=1)).isoformat()
    assert other.effective_date is not None
    content = _csv(
        {"reference": ready.reference.lower(), "kind": "quoted", "occurred_on": day,
         "occurred_at": "09:15", "premium": "5000", f"premium_{ready.lines[0]}": "3000"},
        {"reference": "SUB-NOPE", "kind": "quoted", "occurred_on": day},
        {"insured_name": "  " + other.insured.legal_name.upper() + " ",
         "effective_date": other.effective_date.isoformat(), "kind": "lost", "occurred_on": day},
    )  # fmt: skip
    headers = sign_in("constance")  # the manager loads imports
    response = _load(client, headers, content)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["landed"] == 1 and not body["already_loaded"]
    loaded = body["outcome_import"]
    assert loaded["status"] == "unsettled" and loaded["waiting"] == 2
    problems = {r["line"]: r["problem"] for r in loaded["rows"]}
    assert problems == {3: "unmatched", 4: "ambiguous"}
    (quoted,) = outcomes.of(db, ready)
    assert quoted.source == OutcomeSource.IMPORT and quoted.import_id is not None
    assert quoted.recorded_by_user_id is None and quoted.occurred_at == time(9, 15)
    taken = snapshot.of(db, ready)
    assert taken is not None and taken.reconstructed
    # Nothing was guessed on the ambiguous one.
    assert outcomes.of(db, other) == []

    # The same file again lands nothing twice.
    again = _load(client, headers, content, name="again.csv").json()
    assert again["already_loaded"] and again["outcome_import"]["id"] == loaded["id"]
    assert len(outcomes.of(db, ready)) == 1

    # A person settles the ambiguous row on one submission and dismisses the other.
    url = f"/api/outcome-imports/{loaded['id']}/rows"
    settled = client.post(f"{url}/4/settle", headers=headers, json={"reference": other.reference})
    assert settled.status_code == 200, settled.text
    assert [o.kind for o in outcomes.of(db, other)] == [OutcomeKind.QUOTED, OutcomeKind.LOST]
    assert other.stage == Stage.LOST
    assert client.post(f"{url}/3/dismiss", headers=headers, json={"reason": " "}).status_code == 422
    dismissed = client.post(f"{url}/3/dismiss", headers=headers, json={"reason": "Not ours"})
    assert dismissed.status_code == 200
    final = dismissed.json()
    assert final["status"] == "loaded" and final["waiting"] == 0
    assert {r["line"]: r["state"] for r in final["rows"]} == {3: "dismissed", 4: "landed"}
    assert client.post(f"{url}/3/dismiss", headers=headers, json={"reason": "x"}).status_code == 422


def test_a_bad_row_is_reported_by_its_line_and_the_file_changes_nothing(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    day = _today(db, ready).isoformat()
    content = _csv(
        {"reference": ready.reference, "kind": "quoted", "occurred_on": day},
        {"reference": ready.reference, "kind": "maybe", "occurred_on": day},
        {"reference": ready.reference, "kind": "bound", "occurred_on": day, "premium": "1,000"},
    )
    before = db.scalar(select(func.count()).select_from(OutcomeImport))
    response = _load(client, sign_in("constance"), content)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "line 3" in detail and "line 4" in detail and "nothing was loaded" in detail
    assert db.scalar(select(func.count()).select_from(OutcomeImport)) == before
    assert outcomes.of(db, ready) == []


def test_a_row_the_outcome_rules_refuse_waits_with_the_reason(
    db: Session, ready: Submission, person: Callable[[RoleKey], User]
) -> None:
    day = _today(db, ready)
    content = _csv(
        {"reference": ready.reference, "kind": "quoted", "occurred_on": day.isoformat()},
        # An ending before its quote is refused, as it is for a person.
        {"reference": ready.reference, "kind": "bound",
         "occurred_on": (day - timedelta(days=3)).isoformat()},
    )  # fmt: skip
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    result = imports.load(db, ready.organisation_id, manager, "r.csv", content, day)
    (waiting,) = result.outcome_import.unmatched
    assert waiting["problem"] == "refused" and "before it was quoted" in waiting["reason"]
    assert [o.kind for o in outcomes.of(db, ready)] == [OutcomeKind.QUOTED]
    assert result.outcome_import.status == ImportStatus.UNSETTLED


def test_a_system_of_record_row_replaces_the_line_premium_of_an_imported_quote(
    db: Session, ready: Submission, person: Callable[[RoleKey], User]
) -> None:
    day, line = _today(db, ready), ready.lines[0]
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    row = {"reference": ready.reference, "kind": "quoted", "occurred_on": day.isoformat()}
    imports.load(
        db, ready.organisation_id, manager, "a.csv", _csv({**row, f"premium_{line}": "100"}), day
    )
    result = imports.load(
        db,
        ready.organisation_id,
        manager,
        "b.csv",
        _csv({**row, f"premium_{line}": "120.50", "source": "system_of_record"}),
        day,
    )
    assert result.replaced == 1 and result.landed == 0
    (quoted,) = outcomes.of(db, ready)
    (premium,) = db.scalars(
        select(OutcomeLinePremium).where(OutcomeLinePremium.outcome_id == quoted.id)
    ).all()
    assert premium.premium == Decimal("120.50") and premium.source == OutcomeSource.SYSTEM_OF_RECORD


# -- a quote with no outcome (DP9) -------------------------------------------------------


def test_the_tick_lists_a_quote_with_no_outcome_once_and_ends_nothing(
    db: Session, ready: Submission, underwriter: User
) -> None:
    ready.assigned_underwriter_id = underwriter.id
    as_of = _today(db, ready)
    while as_of.weekday() >= 5:  # a brief is written on a working day
        as_of += timedelta(days=1)
    outcomes.record(
        db, ready, underwriter, kind=OutcomeKind.QUOTED, occurred_on=as_of - timedelta(days=91),
        today=as_of,
    )  # fmt: skip
    org = db.get_one(Organisation, ready.organisation_id)
    brief.write_brief(db, org, underwriter, as_of)
    counts = no_outcome.no_outcome_job(db, org, as_of)
    assert counts["listed"] >= 1
    held = db.scalar(select(Brief).where(Brief.user_id == underwriter.id, Brief.for_date == as_of))
    assert held is not None
    items = [
        i
        for i in held.items
        if i["kind"] == no_outcome.KIND and i["submission_id"] == str(ready.id)
    ]
    assert len(items) == 1 and items[0]["text"].startswith("Quoted, no outcome")
    # Once: running again lists it no more, and it ends nothing.
    no_outcome.no_outcome_job(db, org, as_of)
    db.refresh(held)
    listed = [
        i
        for i in held.items
        if i["kind"] == no_outcome.KIND and i.get("submission_id") == str(ready.id)
    ]
    assert len(listed) == 1
    assert ready.stage == Stage.READY_FOR_RATING
    assert [o.kind for o in outcomes.of(db, ready)] == [OutcomeKind.QUOTED]


def test_a_recent_quote_is_not_listed(db: Session, ready: Submission, underwriter: User) -> None:
    outcomes.record(db, ready, underwriter, kind=OutcomeKind.QUOTED, occurred_on=_today(db, ready))
    assert all(
        s.id != ready.id
        for s, _ in no_outcome.overdue(
            db, db.get_one(Organisation, ready.organisation_id), _today(db, ready)
        )
    )


# -- the seed's history, through the import ----------------------------------------------


def test_the_seeded_history_arrived_through_the_import(db: Session) -> None:
    history = db.scalar(
        select(OutcomeImport).where(OutcomeImport.filename == "synthetic-history-outcomes.csv")
    )
    assert history is not None and history.status == ImportStatus.LOADED
    assert history.unmatched == [] and history.matched == history.row_count > 0
    synthetic = db.scalars(
        select(Outcome).where(Outcome.source == OutcomeSource.SYNTHETIC_HISTORY)
    ).all()
    assert synthetic and all(o.import_id == history.id for o in synthetic)
    assert len(synthetic) == history.row_count
    snapshots = db.scalars(
        select(QuoteSnapshot)
        .join(Outcome, Outcome.id == QuoteSnapshot.outcome_id)
        .where(Outcome.source == OutcomeSource.SYNTHETIC_HISTORY)
    ).all()
    assert snapshots and all(s.reconstructed for s in snapshots)
    # A quoted history submission closed on its ending's date, not the day it was seeded.
    ended = next(o for o in synthetic if o.kind == OutcomeKind.BOUND)
    submission = db.get_one(Submission, ended.submission_id)
    assert submission.stage == Stage.BOUND
    assert submission.closed_at is not None and submission.closed_at.date() == ended.occurred_on
    # Some quotes carry a premium for each line, as the synthetic system reported it.
    assert db.scalar(
        select(func.count())
        .select_from(OutcomeLinePremium)
        .where(OutcomeLinePremium.source == OutcomeSource.SYNTHETIC_HISTORY)
    )


# -- the hand-off ------------------------------------------------------------------------


def test_the_hand_off_leaves_out_a_dropped_lines_endorsements(
    db: Session, underwriter: User
) -> None:
    submission = next(
        s
        for s in db.scalars(
            select(Submission)
            .where(Submission.reference.startswith("SUB-"), Submission.stage == Stage.IN_REVIEW)
            .order_by(Submission.reference)
        )
        if len(s.lines or []) > 1
    )
    endorsements.recommend_on_review(db, submission)
    chosen = endorsements.selected_set(db, submission)
    if not chosen:
        pytest.skip("no endorsement recommended on a submission with two lines")
    dropped = next(iter(chosen))
    submission.dropped_lines = [
        {
            "line": dropped,
            "reason": "Not offered",
            "user_id": str(underwriter.id),
            "at": "2026-01-01",
        }
    ]
    db.flush()
    actions.hand_off(db, submission, underwriter)
    logged = db.scalar(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "handoff.handed_off",
        )
    )
    assert logged is not None and dropped not in logged.details["endorsements"]


# -- review follow-ups ---------------------------------------------------------------------


def test_a_settlement_the_rules_refuse_changes_nothing(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("constance")
    content = _csv(
        {"reference": "SUB-NOPE", "kind": "quoted", "occurred_on": _today(db, ready).isoformat()}
    )
    loaded = _load(client, headers, content).json()["outcome_import"]
    url = f"/api/outcome-imports/{loaded['id']}/rows"
    target = _in_review(db)  # not ready for rating: the outcome rules refuse it
    refused = client.post(f"{url}/2/settle", headers=headers, json={"reference": target.reference})
    assert refused.status_code == 422 and outcomes.of(db, target) == []
    again = client.get(f"/api/outcome-imports/{loaded['id']}", headers=headers).json()
    assert again["rows"][0]["state"] == "waiting"
    assert (
        client.post(
            f"{url}/99/settle", headers=headers, json={"reference": ready.reference}
        ).status_code
        == 404
    )
    assert (
        client.post(f"{url}/2/settle", headers=headers, json={"reference": "SUB-NONE"}).status_code
        == 404
    )
    landed = client.post(f"{url}/2/settle", headers=headers, json={"reference": ready.reference})
    assert landed.status_code == 200 and [o.kind for o in outcomes.of(db, ready)] == [
        OutcomeKind.QUOTED
    ]
    assert (
        client.post(
            f"{url}/2/settle", headers=headers, json={"reference": ready.reference}
        ).status_code
        == 422
    )


@pytest.mark.parametrize(
    ("content", "says"),
    [
        (b"", "empty"),
        (b"kind,occurred_on,colour\nquoted,2026-01-01,red\n", "not in the layout"),
        (b"reference,kind\nSUB-1,quoted\n", "columns missing"),
        (b"kind,kind,occurred_on\nquoted,quoted,2026-01-01\n", "more than once"),
        (b"reference,kind,occurred_on\n", "no rows"),
        ("reference,kind,occurred_on\nSUB-1,quoted,2026-01-01\n".encode("utf-16"), "UTF-8"),
        (b"reference,kind,occurred_on\nSUB-1,quoted,2026-01-01,extra\n", "more cells"),
        (b"reference,kind,occurred_on\nSUB-1,quoted,20260101\n", "YYYY-MM-DD"),
        (b"reference,kind,occurred_on,occurred_at\nSUB-1,quoted,2026-01-01,14:30:05\n", "HH:MM"),
        (b"reference,kind,occurred_on\nSUB-1,indicated,2026-01-01\n", "figure"),
        (
            b'reference,kind,occurred_on,note\nSUB-1,quoted,2026-01-01,"' + b"x" * 200_000 + b'"\n',
            "CSV",
        ),
    ],
)
def test_a_file_that_cannot_be_read_is_refused_whole(content: bytes, says: str) -> None:
    with pytest.raises(imports.Refused) as refused:
        imports.read(content)
    assert says in str(refused.value) + str(refused.value.errors)


def test_an_unreadable_row_is_named_by_its_line_in_the_file() -> None:
    content = b"reference,kind,occurred_on\nSUB-1,quoted,2026-01-01\n\nSUB-2,maybe,2026-01-01\n"
    with pytest.raises(imports.Refused) as refused:
        imports.read(content)
    assert [e["line"] for e in refused.value.errors] == [4]


def test_the_same_outcomes_in_another_file_are_held_and_land_nothing(
    db: Session, ready: Submission, person: Callable[[RoleKey], User]
) -> None:
    day = _today(db, ready).isoformat()
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    row = {"reference": ready.reference, "kind": "quoted", "occurred_on": day}
    first = imports.load(db, ready.organisation_id, manager, "a.csv", _csv(row), _today(db, ready))
    assert first.landed == 1
    # Other bytes, the same outcome, an import's line premium: held, nothing added.
    later = _csv({**row, "note": "again", f"premium_{ready.lines[0]}": "10"})
    second = imports.load(db, ready.organisation_id, manager, "b.csv", later, _today(db, ready))
    assert (second.landed, second.held, second.replaced) == (0, 1, 0)
    (quoted,) = outcomes.of(db, ready)
    assert (
        db.scalars(
            select(OutcomeLinePremium).where(OutcomeLinePremium.outcome_id == quoted.id)
        ).all()
        == []
    )


def test_an_unassigned_quote_is_listed_in_no_brief(
    db: Session, ready: Submission, underwriter: User
) -> None:
    ready.assigned_underwriter_id = None
    as_of = _today(db, ready)
    outcomes.record(
        db,
        ready,
        underwriter,
        kind=OutcomeKind.QUOTED,
        occurred_on=as_of - timedelta(days=200),
        today=as_of,
    )
    org = db.get_one(Organisation, ready.organisation_id)
    assert any(s.id == ready.id for s, _ in no_outcome.overdue(db, org, as_of))
    no_outcome.no_outcome_job(db, org, as_of)
    assert not db.scalar(
        select(func.count())
        .select_from(Brief)
        .where(Brief.items.contains([{"kind": no_outcome.KIND, "submission_id": str(ready.id)}]))
    )


def test_an_indicated_figure_is_not_a_premium_in_the_portfolio(
    db: Session, ready: Submission, underwriter: User
) -> None:
    from app.portfolio import views

    outcomes.record(
        db, ready, underwriter, kind=OutcomeKind.INDICATED, occurred_on=_today(db, ready),
        premium=Decimal("777.00"),
    )  # fmt: skip

    class Entry:
        id, reference = ready.id, ready.reference
        outcomes = outcomes.of(db, ready)

    assert views.premiums(db, ready.organisation_id, [Entry()]) == []  # type: ignore[list-item]


# -- Codex round 1 -------------------------------------------------------------------------


def test_the_indication_is_not_offered_once_quoted(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    assert _record(client, headers, ready, kind="quoted").status_code == 200
    url = f"/api/submissions/{ready.id}/drafts"
    listed = client.get(url, headers=headers).json()
    assert "indication" not in [t["value"] for t in listed["templates"]]
    body = {"template": "indication", "figure": "10"}
    assert client.post(url, headers=headers, json=body).status_code == 422


def test_on_one_day_the_times_keep_the_order(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    day = date.today().isoformat()
    at_three = {"occurred_on": day, "occurred_at": "15:00"}
    assert (
        _record(client, headers, ready, kind="indicated", premium="5", **at_three).status_code
        == 200
    )
    early = {"occurred_on": day, "occurred_at": "09:00"}
    response = _record(client, headers, ready, kind="quoted", **early)
    assert response.status_code == 422 and "before it was indicated" in response.json()["detail"]
    later = {"occurred_on": day, "occurred_at": "16:00"}
    assert _record(client, headers, ready, kind="quoted", **later).status_code == 200
    response = _record(client, headers, ready, kind="lost", occurred_on=day, occurred_at="15:30")
    assert response.status_code == 422 and "before it was quoted" in response.json()["detail"]
    # A time on one side only: the date alone decides.
    assert _record(client, headers, ready, kind="lost", occurred_on=day).status_code == 200


def test_the_waiting_rows_come_a_page_at_a_time(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    from app.handoff import shapes

    day = _today(db, ready).isoformat()
    rows = [
        {"reference": f"SUB-NONE-{n}", "kind": "quoted", "occurred_on": day} for n in range(120)
    ]
    headers = sign_in("constance")
    loaded = _load(client, headers, _csv(*rows)).json()["outcome_import"]
    assert loaded["waiting"] == 120 and len(loaded["rows"]) == shapes.IMPORT_PAGE
    url = f"/api/outcome-imports/{loaded['id']}"
    last = client.get(url, headers=headers, params={"offset": 100}).json()
    assert last["offset"] == 100 and [r["line"] for r in last["rows"]] == list(range(102, 122))


# -- Codex round 2 -------------------------------------------------------------------------


def test_the_indication_draft_is_done_once_an_indication_is_recorded(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    assert _record(client, headers, ready, kind="indicated", premium="5").status_code == 200
    listed = client.get(f"/api/submissions/{ready.id}/drafts", headers=headers).json()
    assert "indication" not in [t["value"] for t in listed["templates"]]


def test_a_quote_exactly_the_days_old_is_not_yet_listed(
    db: Session, ready: Submission, underwriter: User
) -> None:
    as_of = _today(db, ready)
    days = no_outcome.DEFAULT_DAYS
    outcomes.record(
        db, ready, underwriter, kind=OutcomeKind.QUOTED, occurred_on=as_of - timedelta(days=days),
        today=as_of,
    )  # fmt: skip
    org = db.get_one(Organisation, ready.organisation_id)
    assert all(s.id != ready.id for s, _ in no_outcome.overdue(db, org, as_of))
    assert any(s.id == ready.id for s, _ in no_outcome.overdue(db, org, as_of + timedelta(days=1)))


def test_an_old_import_with_rows_waiting_stays_listed(
    db: Session, ready: Submission, person: Callable[[RoleKey], User]
) -> None:
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    day = _today(db, ready)
    waiting = imports.load(
        db, ready.organisation_id, manager, "old.csv",
        _csv({"reference": "SUB-NONE", "kind": "quoted", "occurred_on": day.isoformat()}), day,
    ).outcome_import  # fmt: skip
    for n in range(3):
        imports.load(
            db, ready.organisation_id, manager, f"n{n}.csv",
            _csv({"reference": ready.reference, "kind": "quoted", "occurred_on": day.isoformat(),
                  "note": str(n)}), day,
        )  # fmt: skip
    listed = imports.imports_of(db, ready.organisation_id, limit=1)
    assert waiting.id in [i.id for i in listed]


# -- the owner's answers, 22 November 2026 -------------------------------------------------


def test_lost_after_an_indication_with_no_quote_is_not_a_quote(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    assert _record(client, headers, ready, kind="indicated", premium="5").status_code == 200
    response = _record(client, headers, ready, kind="lost", note="Went elsewhere")
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "lost"
    assert [o.kind for o in outcomes.of(db, ready)] == [OutcomeKind.INDICATED, OutcomeKind.LOST]
    assert snapshot.of(db, ready) is None
    quoted = db.scalar(
        select(func.count())
        .select_from(Submission)
        .where(Submission.id == ready.id, filters.outcome_condition(OutcomeKind.QUOTED))
    )
    assert quoted == 0


def test_bound_after_an_indication_still_brings_its_quote(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    assert _record(client, headers, ready, kind="indicated", premium="5").status_code == 200
    assert _record(client, headers, ready, kind="bound", premium="6").status_code == 200
    kinds = [o.kind for o in outcomes.of(db, ready)]
    assert kinds == [OutcomeKind.INDICATED, OutcomeKind.QUOTED, OutcomeKind.BOUND]


# -- whose file it is ----------------------------------------


def test_another_underwriters_file_takes_no_outcome_and_no_indication(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission,
    person: Callable[[RoleKey], User], assign_to: Callable[[Submission, str], None],
) -> None:  # fmt: skip
    assign_to(ready, "tobias")  # another underwriter's file
    headers = sign_in("priya")
    response = _record(client, headers, ready, kind="quoted")
    assert response.status_code == 409 and "Assigned to someone else" in response.json()["detail"]
    url = f"/api/submissions/{ready.id}/drafts"
    listed = client.get(url, headers=headers).json()
    assert "indication" not in [t["value"] for t in listed["templates"]]
    body = {"template": "indication", "figure": "10"}
    assert client.post(url, headers=headers, json=body).status_code == 422
    detail = client.get(f"/api/submissions/{ready.id}", headers=headers).json()
    record = next(a for a in detail["allowed_actions"] if a["name"] == "record_outcome")
    assert not record["allowed"] and record["role_allows"]
    # Its own underwriter, and the manager, may.
    assert (
        _record(client, sign_in("tobias"), ready, kind="indicated", premium="5").status_code == 200
    )
    assert _record(client, sign_in("constance"), ready, kind="quoted").status_code == 200
    assert outcomes.of(db, ready)


def test_an_unassigned_file_must_be_assigned_before_an_outcome(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    ready.assigned_underwriter_id = None
    db.flush()
    response = _record(client, sign_in("priya"), ready, kind="quoted")
    assert response.status_code == 409 and "Not assigned yet" in response.json()["detail"]


def test_a_supporting_role_records_outcomes_on_any_file(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission,
    assign_to: Callable[[Submission, str], None],
) -> None:  # fmt: skip
    assign_to(ready, "tobias")
    assert _record(client, sign_in("dexter"), ready, kind="quoted").status_code == 200
