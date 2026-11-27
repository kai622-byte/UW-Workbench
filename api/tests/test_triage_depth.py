"""Triage's depth: assignment rules, dropping a line, the queue's new
columns, and the hit ratio by office and by industry type."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app import decisions
from app.enums import DecisionKind, Line, RoleKey, ScoreState, Stage
from app.models import (
    ActivityEvent,
    AssignmentRule,
    DecisionBasis,
    Event,
    Fact,
    Score,
    Submission,
    User,
)
from app.queue.shapes import underwriters
from app.triage import assignment, run
from app.triage.score import current_score
from app.workflow import moves
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]


def _cleared(db: Session, submission: Submission) -> Submission:
    """A seeded triaged submission put back to cleared, unassigned, with no score."""
    for score in db.scalars(select(Score).where(Score.submission_id == submission.id)):
        score.is_current = False
    submission.stage = Stage.CLEARED
    submission.assigned_underwriter_id = None
    db.flush()
    return submission


def _triaged(db: Session, *, lines: int = 1, state: ScoreState | None = None) -> Submission:
    query = (
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .where(Submission.stage == Stage.TRIAGED)
        .order_by(Submission.reference)
    )
    if state is not None:
        query = query.where(Score.state == state)
    return next(s for s in db.scalars(query) if len(s.lines) >= lines and not s.dropped_lines)


def _assigned_to_priya(db: Session, submission: Submission) -> Submission:
    """Deciding is the assigned underwriter's, whichever way the seed assigned the book."""
    priya = db.scalars(select(User).where(User.name.startswith("Priya"))).one()
    submission.assigned_underwriter_id = priya.id
    db.flush()
    return submission


# -- assignment rules ----------------------------------------------------------------------


def test_the_seed_assigned_the_triaged_book_by_its_two_rules(db: Session) -> None:
    rules = list(db.scalars(select(AssignmentRule).order_by(AssignmentRule.ordinal)))
    assert [r.ordinal for r in rules] == [1, 2]
    by_rule = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.action == assignment.ASSIGNED,
            ActivityEvent.details["rule_id"].astext.is_not(None),
        )
    ).all()
    assert by_rule, "the seed assigned through the rules"
    team = set(rules[0].team or [])
    auto = [e for e in by_rule if e.details["rule_id"] == str(rules[0].id)]
    assert {e.details["to_user_id"] for e in auto} == team, "the team is taken in turn"
    for entry in by_rule:
        assert entry.actor_label == assignment.ACTOR
        assert f"assignment rule {entry.details['rule_ordinal']}" in entry.summary
    # Each assignment writes the `assigned` event.
    assert db.scalar(
        select(Event).where(Event.activity_event_id == by_rule[0].id, Event.kind == "assigned")
    )


def test_the_first_matching_rule_assigns_and_the_file_says_which(
    db: Session, person: Callable[[RoleKey], User], client: TestClient, sign_in: SignIn
) -> None:
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    people = underwriters(db, manager.organisation_id)
    submission = _triaged(db)
    _cleared(db, submission)
    assignment.replace(
        db,
        manager,
        [
            assignment.RuleIn(broker_id=submission.broker_id, assign_to_user_id=people[0].id),
            assignment.RuleIn(assign_to_user_id=people[1].id),
        ],
    )
    run.triage(db, submission)
    assert submission.stage == Stage.TRIAGED
    assert submission.assigned_underwriter_id == people[0].id
    db.commit()
    answer = client.get(f"/api/submissions/{submission.id}/triage", headers=sign_in("priya"))
    assert answer.json()["assigned_by"]["rule_ordinal"] == 1


def test_an_assigned_submission_is_left_alone(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    people = underwriters(db, manager.organisation_id)
    submission = _triaged(db)
    _cleared(db, submission)
    submission.assigned_underwriter_id = people[2].id
    assignment.replace(db, manager, [assignment.RuleIn(assign_to_user_id=people[0].id)])
    run.triage(db, submission)
    assert submission.assigned_underwriter_id == people[2].id


def test_a_rule_that_names_a_missing_value_does_not_match(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    people = underwriters(db, manager.organisation_id)
    submission = _triaged(db)
    _cleared(db, submission)
    assignment.replace(db, manager, [assignment.RuleIn(state="ZZ", assign_to_user_id=people[0].id)])
    run.triage(db, submission)
    assert submission.assigned_underwriter_id is None


def test_keeping_the_rules(client: TestClient, sign_in: SignIn, db: Session) -> None:
    headers = sign_in("constance")
    answer = client.get("/api/triage/assignment-rules", headers=headers).json()
    assert answer["can_manage"] and len(answer["rules"]) == 2
    first = answer["underwriters"][0]["id"]
    refused = client.put(
        "/api/triage/assignment-rules",
        headers=headers,
        json={"rules": [{"line": "general_liability"}]},
    )
    assert refused.status_code == 422, "a rule needs an underwriter or a team"
    kept = client.put(
        "/api/triage/assignment-rules",
        headers=headers,
        json={"rules": [{"state": "tx", "assign_to_user_id": first}]},
    )
    assert kept.status_code == 200, kept.text
    rule = kept.json()["rules"][0]
    assert rule["state"] == "TX" and rule["words"].startswith("Rule 1: in TX")
    logged = db.scalars(
        select(ActivityEvent).where(ActivityEvent.action == assignment.RULES_CHANGED)
    ).all()
    assert any(e.details["before"] and e.details["after"] for e in logged)
    # The CUO reads the list but cannot keep it.
    owner = sign_in("margarethe")
    assert client.get("/api/triage/assignment-rules", headers=owner).json()["can_manage"] is False
    refused = client.put("/api/triage/assignment-rules", headers=owner, json={"rules": []})
    assert refused.status_code == 403


# -- dropping a line ---------------------------------------------------------------------


def _drop(client: TestClient, headers: dict[str, str], submission: Submission, **body: Any) -> Any:
    return client.post(
        f"/api/submissions/{submission.id}/triage/drop-line", headers=headers, json=body
    )


def test_the_seed_dropped_one_line(db: Session) -> None:
    dropped = [s for s in db.scalars(select(Submission)) if s.dropped_lines]
    assert len(dropped) == 1
    factors = current_score(db, dropped[0]).factors  # type: ignore[union-attr]
    assert factors["dropped"][0]["line"] == dropped[0].dropped_lines[0]["line"]
    assert dropped[0].dropped_lines[0]["line"] not in {r["line"] for r in factors["lines"]}


def test_a_dropped_line_leaves_the_score_and_is_restored(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _assigned_to_priya(db, _triaged(db, lines=2))
    before = current_score(db, submission)
    assert before is not None
    line = submission.lines[0]
    headers = sign_in("priya")
    assert _drop(client, headers, submission, line=line).status_code == 409, "needs a reason"
    answer = _drop(client, headers, submission, line=line, reason="Placed elsewhere")
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert [d["line"] for d in body["dropped"]] == [line]
    assert line not in {row["line"] for row in body["lines"]}
    for item in body["unevaluated"]:
        assert item["line"] != line
    db.expire_all()
    basis = db.scalar(
        select(DecisionBasis).where(
            DecisionBasis.submission_id == submission.id,
            DecisionBasis.decision == DecisionKind.LINE_DROPPED,
            DecisionBasis.current.is_(True),
        )
    )
    assert basis is not None
    event = db.scalar(
        select(Event).where(Event.submission_id == submission.id, Event.kind == "line_dropped")
    )
    assert event is not None and event.line == line, "the event names the line"
    # Restored, the line counts again.
    restored = client.post(
        f"/api/submissions/{submission.id}/triage/restore-line",
        headers=sign_in("priya"),
        json={"line": line},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["dropped"] == []
    assert line in {row["line"] for row in restored.json()["lines"]}


def test_the_last_line_cannot_be_dropped(client: TestClient, sign_in: SignIn, db: Session) -> None:
    submission = _assigned_to_priya(db, _triaged(db, lines=2))
    headers = sign_in("priya")
    for line in submission.lines[:-1]:
        response = _drop(client, headers, submission, line=line, reason="Not wanted")
        assert response.status_code == 200, response.text
        db.expire_all()
    actions = client.get(f"/api/submissions/{submission.id}", headers=headers).json()
    names = {a["name"] for a in actions["allowed_actions"]}
    assert "drop_line" not in names and "restore_line" in names
    db.expire_all()
    last = submission.lines[-1]
    refused = _drop(client, headers, submission, line=last, reason="Not wanted")
    assert refused.status_code == 409


def test_a_change_to_a_dropped_lines_value_names_the_decision(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    from app.triage import lines

    submission = _triaged(db, lines=2)
    line = submission.lines[0]
    lines.drop(db, submission, person(RoleKey.UNDERWRITER), line, "Placed elsewhere")
    db.flush()
    fact = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.field.like(f"requested_coverage.{line}.%"),
        )
    ).first()
    assert fact is not None, "the seeded line has values"
    old = fact.value
    fact.value = "changed" if old != "changed" else "changed again"
    decisions.fact_changed(db, [(fact, old, True)])
    assert any(
        a.get("code") == "decision_may_not_hold" and a.get("decision") == "line_dropped"
        for a in submission.attention or []
    )


def test_when_every_remaining_line_is_adverse_a_decline_is_suggested(db: Session) -> None:
    """A submission whose Adverse lines are all that remain once the others are dropped."""
    from app.triage import lines

    candidates = db.scalars(
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .where(Submission.stage == Stage.TRIAGED, Score.state == ScoreState.SCORED)
        .order_by(Submission.reference)
    ).all()
    for submission in candidates:
        score = current_score(db, submission)
        assert score is not None
        adverse = [r["line"] for r in score.factors["lines"] if r["decline_suggested"]]
        others = [x for x in submission.lines if x not in adverse]
        if adverse and others and not submission.dropped_lines:
            user = db.scalars(select(User)).first()
            assert user is not None
            for line in others:
                lines.drop(db, submission, user, line, "Not wanted")
            after = current_score(db, submission)
            assert after is not None and after.state == ScoreState.DECLINE_SUGGESTED
            assert submission.stage == Stage.TRIAGED, "a suggestion, never a decline"
            return
    # The seeded book has no partly Adverse submission: nothing to show.


# -- the queue and the records ----------------------------------------------------------


def test_the_queue_shows_the_sic_code_and_office_and_filters_by_them(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    headers = sign_in("constance")
    page = client.get("/api/submissions?page_size=200", headers=headers).json()
    with_office = [i for i in page["items"] if i["office"]]
    with_sic = [i for i in page["items"] if i["sic_code"]]
    assert with_office and with_sic
    office = with_office[0]["office"]["id"]
    only = client.get(f"/api/submissions?office_id={office}", headers=headers).json()
    assert only["items"] and all(i["office"]["id"] == office for i in only["items"])
    code = with_sic[0]["sic_code"]
    only = client.get(f"/api/submissions?sic_code={code}", headers=headers).json()
    assert all(i["sic_code"] == code for i in only["items"])
    sorted_page = client.get("/api/submissions?sort=office&order=asc", headers=headers)
    assert sorted_page.status_code == 200
    options = client.get("/api/submissions/filters", headers=headers).json()
    assert office in {o["id"] for o in options["offices"]}


def test_hit_ratio_by_broker_office_and_industry_type_with_counts(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    headers = sign_in("margarethe")
    totals = set()
    for by in ("broker", "office", "industry_type"):
        answer = client.get(f"/api/triage/hit-ratios?by={by}", headers=headers)
        assert answer.status_code == 200, answer.text
        body = answer.json()
        assert body["items"], by
        # Every group's counts add up to the book's.
        assert sum(i["quotes"] for i in body["items"]) == body["book_quotes"]
        assert sum(i["binds"] for i in body["items"]) == body["book_binds"]
        for item in body["items"]:
            assert item["enough_history"] == (item["quotes"] >= body["min_quotes"])
            if not item["unknown"]:
                assert item["name"], (by, item)
        totals.add(body["book_quotes"])
    assert len(totals) == 1, "the same book whatever the grouping"
    # A scored submission's likelihood to bind lists its three records.
    submission = _triaged(db, state=ScoreState.SCORED)
    triage = client.get(f"/api/submissions/{submission.id}/triage", headers=headers).json()
    records = triage["likelihood_to_bind"]["records"]
    assert [r["by"] for r in records] == ["broker", "office", "industry_type"]


def test_moving_stage_does_not_assign(db: Session, person: Callable[[RoleKey], User]) -> None:
    """Assigning moves no stage, and moving a stage assigns only on entering triaged."""
    submission = _triaged(db)
    before = submission.assigned_underwriter_id
    moves.move_stage(db, submission, Stage.IN_REVIEW, user=person(RoleKey.UNDERWRITER))
    assert submission.assigned_underwriter_id == before


def test_a_rule_names_only_active_underwriters_of_the_organisation(
    client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("constance")
    me = client.get("/api/me", headers=headers).json()["id"]
    refused = client.put(
        "/api/triage/assignment-rules",
        headers=headers,
        json={"rules": [{"assign_to_user_id": me}]},
    )
    assert refused.status_code == 422 and "active underwriter" in refused.json()["detail"]
    stranger = "00000000-0000-0000-0000-000000000001"
    refused = client.put(
        "/api/triage/assignment-rules",
        headers=headers,
        json={"rules": [{"team": [stranger]}]},
    )
    assert refused.status_code == 422
    refused = client.put(
        "/api/triage/assignment-rules",
        headers=headers,
        json={"rules": [{"state": "T1", "assign_to_user_id": me}]},
    )
    assert refused.status_code == 422


def test_a_team_is_taken_in_turn_and_keeps_its_turn_when_the_list_is_saved(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    a, b = underwriters(db, manager.organisation_id)[:2]
    submissions = db.scalars(
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .where(Submission.stage == Stage.TRIAGED)
        .order_by(Submission.reference)
    ).all()[:3]
    assignment.replace(db, manager, [assignment.RuleIn(team=[a.id, b.id])])
    given = []
    for n, submission in enumerate(submissions):
        if n == 2:  # saving the list again keeps the team's turn
            assignment.replace(db, manager, [assignment.RuleIn(team=[a.id, b.id], state=None)])
        _cleared(db, submission)
        run.triage(db, submission)
        given.append(submission.assigned_underwriter_id)
    assert given[0] != given[1] and given[2] == given[0]


def test_a_line_is_refused_when_it_cannot_be_dropped_or_restored(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _triaged(db, lines=3)
    headers = sign_in("priya")
    line = submission.lines[0]
    path = f"/api/submissions/{submission.id}/triage"
    assert (
        client.post(f"{path}/restore-line", headers=headers, json={"line": line}).status_code == 409
    )
    other = next((x.value for x in Line if x.value not in submission.lines), None)
    if other is not None:
        assert _drop(client, headers, submission, line=other, reason="x").status_code == 409
    assert _drop(client, headers, submission, line="nonsense", reason="x").status_code == 409
    assert _drop(client, headers, submission, line=line, reason="x").status_code == 200
    db.expire_all()
    assert _drop(client, headers, submission, line=line, reason="x").status_code == 409


def test_an_unknown_on_every_line_leaves_the_score_when_only_a_dropped_line_lacked_it() -> None:
    """A rule on every requested line names no line when it could not be evaluated: it is
    left out when each line still requested has the value (DP10)."""
    from types import SimpleNamespace

    from app.enums import RuleSubject
    from app.models import Rule, RuleResult
    from app.triage.score import _unknown_only_on_dropped

    rule = Rule(applies_to=RuleSubject.LINE, line=None)
    result = RuleResult(subjects=[], missing_fields=["governing_state"])

    class StandIn:
        def __init__(self, missing_on: set[str]) -> None:
            self.missing_on = missing_on

        def read(self, subject: Any, field: str) -> Any:
            return SimpleNamespace(missing=subject.line.value in self.missing_on)

    kept = [Line.GENERAL_LIABILITY]
    gone = {Line.COMMERCIAL_AUTO.value}
    assert _unknown_only_on_dropped(rule, result, gone, kept, StandIn(set()))  # type: ignore[arg-type]
    still = StandIn({Line.GENERAL_LIABILITY.value})
    assert not _unknown_only_on_dropped(rule, result, gone, kept, still)  # type: ignore[arg-type]
    assert not _unknown_only_on_dropped(rule, result, set(), kept, StandIn(set()))  # type: ignore[arg-type]
