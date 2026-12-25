"""The hand-off end to end: endorsements recommended on entering review from the approved
endorsement rules (the owner's grid), adjusted by a person with a reason, run again
keeping a person's changes, a draft version changing nothing until approved, the
hand-off logged with what it rested on, and the CUO's grid."""

from __future__ import annotations

import io
from collections.abc import Callable

import openpyxl
import pytest
from app import approval
from app.enums import (
    ActorType,
    ConfigKind,
    Decision,
    DecisionKind,
    EvaluationKind,
    EvaluationTrigger,
    Line,
    RoleKey,
    RuleResultKind,
    ScoreState,
    Stage,
    VersionStatus,
)
from app.handoff import endorsements
from app.models import (
    ActivityEvent,
    Approval,
    ConfigVersion,
    DecisionBasis,
    EndorsementSelection,
    Fact,
    RuleResult,
    Score,
    Submission,
    User,
)
from app.rules import versions
from app.rules.evaluate import current_evaluation
from app.rules.industry import Industry, industry_of
from app.rules.loader import load_rules_file
from app.workflow import handoff as actions
from app.workflow import moves
from app.workflow import triage as triage_actions
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_synth.inputs import ENDORSEMENT_RULES

SignIn = Callable[[str], dict[str, str]]
Assign = Callable[[Submission, str], None]


def _grid() -> dict[tuple[str, str], set[str]]:
    """(industry type, line) → the endorsement codes the owner's grid gives, read from
    the derived rules file."""
    book = openpyxl.load_workbook(ENDORSEMENT_RULES, read_only=True)
    rows = list(book["Rules"].iter_rows(values_only=True))
    header = list(rows[0])
    at = {name: header.index(name) for name in ("Line", "Value 1", "Endorsement")}
    grid: dict[tuple[str, str], set[str]] = {}
    for row in rows[1:]:
        grid.setdefault((str(row[at["Value 1"]]), str(row[at["Line"]])), set()).add(
            str(row[at["Endorsement"]])
        )
    return grid


def _in_review(db: Session) -> list[Submission]:
    return list(
        db.scalars(
            select(Submission)
            .where(Submission.reference.startswith("SUB-"), Submission.stage == Stage.IN_REVIEW)
            .order_by(Submission.reference)
        )
    )


def _triaged(db: Session, state: ScoreState) -> Submission:
    return db.scalars(
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .where(Submission.stage == Stage.TRIAGED, Score.state == state)
        .order_by(Submission.reference)
        .limit(1)
    ).one()


def _selected(db: Session, submission: Submission) -> dict[str, set[str]]:
    return {line: set(codes) for line, codes in endorsements.selected_set(db, submission).items()}


def _changed_rules_file(industry: str, line: str, frm: str, to: str) -> bytes:
    """The rules file with one cell's endorsement `frm` swapped for `to`."""
    book = openpyxl.load_workbook(ENDORSEMENT_RULES)
    sheet = book["Rules"]
    header = [c.value for c in sheet[1]]
    col = {name: header.index(name) for name in ("Line", "Value 1", "Endorsement")}
    for row in sheet.iter_rows(min_row=2):
        if (
            row[col["Value 1"]].value == industry
            and row[col["Line"]].value == line
            and str(row[col["Endorsement"]].value) == frm
        ):
            row[col["Endorsement"]].value = to
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


# -- the seeded book and the owner's grid ------------------------------------------------


def test_the_seed_approved_the_endorsement_rules_through_two_people(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    version = db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.ENDORSEMENT_RULES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ).one()
    owner = person(RoleKey.CONFIGURATION_OWNER)
    assert version.created_by_user_id == owner.id
    rounds = db.scalars(select(Approval).where(Approval.version_id == version.id)).all()
    assert [(r.submitted_by_user_id, r.decided_by_user_id) for r in rounds] == [
        (owner.id, person(RoleKey.CONFIGURATION_APPROVER).id)
    ]
    handed = db.scalars(
        select(ActivityEvent).where(ActivityEvent.action == "handoff.handed_off")
    ).all()
    assert handed and all(e.actor_type == ActorType.USER for e in handed)


def test_each_requested_line_gets_exactly_its_endorsements_from_the_grid(db: Session) -> None:
    grid = _grid()
    checked = 0
    for submission in _in_review(db):
        industry = industry_of(db, submission)
        if not isinstance(industry, Industry):
            continue
        chosen = _selected(db, submission)
        for line in Line:
            if line.value in submission.lines:
                expected = grid[(industry.key, line.value)]
                assert len(expected) == 3
                assert chosen.get(line.value) == expected, (submission.reference, line)
                checked += 1
            else:
                assert line.value not in chosen, "a line not requested gets none"
        # Each recommendation points at the rule result that fired for it.
        for row in endorsements.selections(db, submission):
            assert row.recommended and row.selected and row.rule_result_id
            result = db.get(RuleResult, row.rule_result_id)
            assert result is not None and result.result == RuleResultKind.FIRED
    assert checked > 0


def test_no_sic_code_gives_could_not_be_evaluated_not_an_empty_set(
    client: TestClient, sign_in: SignIn, db: Session, person: Callable[[RoleKey], User]
) -> None:
    submission = _triaged(db, ScoreState.NEEDS_INFORMATION)
    assert not (submission.insured.sic_code or "").strip() or not isinstance(
        industry_of(db, submission), Industry
    )
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    triage_actions.send_on_to_review(db, submission, manager, "Broker will send the class")
    endorsements.on_stage(db, submission, moves.Move(Stage.TRIAGED, Stage.IN_REVIEW))
    evaluation = current_evaluation(db, submission, EvaluationKind.ENDORSEMENT_RULES)
    assert evaluation is not None
    results = {
        r.result
        for r in db.scalars(select(RuleResult).where(RuleResult.evaluation_id == evaluation.id))
    }
    assert RuleResultKind.FIRED not in results
    assert RuleResultKind.COULD_NOT_EVALUATE in results
    body = client.get(f"/api/submissions/{submission.id}/handoff", headers=sign_in("priya")).json()
    for line in body["lines"]:
        assert line["selections"] == []
        assert line["could_not_evaluate"] == ["industry_type"]
        assert line["could_not_evaluate_labels"] == ["Industry type"]


def test_the_listener_recommends_on_entering_review_once(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    submission = _triaged(db, ScoreState.SCORED)
    triage_actions.move_to_review(db, submission, person(RoleKey.UNDERWRITER))
    move = moves.Move(Stage.TRIAGED, Stage.IN_REVIEW)
    endorsements.on_stage(db, submission, move)
    first = current_evaluation(db, submission, EvaluationKind.ENDORSEMENT_RULES)
    assert first is not None and first.trigger == EvaluationTrigger.REVIEW_STARTED
    assert _selected(db, submission)
    endorsements.on_stage(db, submission, move)  # safe to run again: nothing missing
    again = current_evaluation(db, submission, EvaluationKind.ENDORSEMENT_RULES)
    assert again is not None and again.id == first.id
    basis = db.scalar(
        select(DecisionBasis).where(
            DecisionBasis.submission_id == submission.id,
            DecisionBasis.decision == DecisionKind.ENDORSEMENT_SELECTION,
            DecisionBasis.current.is_(True),
        )
    )
    assert basis is not None
    assert {f["field"] for f in basis.facts} >= {"sic_code", "lines"}


def test_without_approved_endorsement_rules_it_waits_and_says_so(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    for version in db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.ENDORSEMENT_RULES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ):
        version.status = VersionStatus.SUPERSEDED
    db.flush()
    submission = _triaged(db, ScoreState.SCORED)
    triage_actions.move_to_review(db, submission, person(RoleKey.UNDERWRITER))
    assert endorsements.recommend_on_review(db, submission) is None
    assert [a["code"] for a in submission.attention if a["code"] == endorsements.WAITING] == [
        endorsements.WAITING
    ]
    with pytest.raises(endorsements.Refused):
        endorsements.run_again(db, submission, person(RoleKey.UNDERWRITER))


# -- adjusting -------------------------------------------------------------------------------


def test_a_change_needs_a_reason_and_is_logged(
    client: TestClient, sign_in: SignIn, db: Session, assign_to: Assign
) -> None:
    submission = _in_review(db)[0]
    assign_to(submission, "priya")
    line = submission.lines[0]
    codes = sorted(_selected(db, submission)[line], key=endorsements.code_order)
    headers = sign_in("priya")
    url = f"/api/submissions/{submission.id}/endorsements"
    change = {"line": line, "endorsement_code": codes[0], "selected": False}
    assert client.post(url, headers=headers, json={**change, "reason": ""}).status_code == 422
    assert client.post(url, headers=headers, json={**change, "reason": "  "}).status_code == 409

    response = client.post(url, headers=headers, json={**change, "reason": "Not needed here"})
    assert response.status_code == 200, response.text
    on_line = next(x for x in response.json()["lines"] if x["line"] == line)
    removed = next(
        s for s in on_line["selections"] if s["selection"]["endorsement"]["code"] == codes[0]
    )
    assert removed["selection"]["selected"] is False and removed["selection"]["recommended"] is True
    assert removed["selection"]["change_reason"] == "Not needed here"
    assert removed["changed_by"]["name"]
    assert removed["rule"]["wording"].startswith("On ")
    # Removing it again is refused; adding one that is not recommended needs a reason too.
    assert client.post(url, headers=headers, json={**change, "reason": "again"}).status_code == 409
    extra = next(e["code"] for e in response.json()["catalogue"] if e["code"] not in codes)
    added = client.post(
        url,
        headers=headers,
        json={"line": line, "endorsement_code": extra, "selected": True, "reason": "Broker asked"},
    )
    assert added.status_code == 200, added.text
    assert _selected(db, submission)[line] == (set(codes) - {codes[0]}) | {extra}
    # A line that is not requested, or a code not in the catalogue, is refused.
    other = next(x.value for x in Line if x.value not in submission.lines)
    body = {"line": other, "endorsement_code": extra, "selected": True, "reason": "x"}
    assert client.post(url, headers=headers, json=body).status_code == 409
    body = {"line": line, "endorsement_code": "999", "selected": True, "reason": "x"}
    assert client.post(url, headers=headers, json=body).status_code == 409

    events = db.scalars(
        select(ActivityEvent)
        .where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action.in_(("handoff.endorsement_added", "handoff.endorsement_removed")),
        )
        .order_by(ActivityEvent.occurred_at)
    ).all()
    assert [e.details["reason"] for e in events][-2:] == ["Not needed here", "Broker asked"]
    assert all(e.actor_type == ActorType.USER for e in events)


def test_running_again_keeps_a_persons_changes_and_says_what_differs(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    person: Callable[[RoleKey], User],
    assign_to: Assign,
) -> None:
    submission = _in_review(db)[0]
    assign_to(submission, "priya")
    underwriter = person(RoleKey.UNDERWRITER)
    line = submission.lines[0]
    codes = sorted(_selected(db, submission)[line], key=endorsements.code_order)
    extra = next(str(n) for n in range(1, 16) if str(n) not in codes)
    actions.adjust_endorsements(
        db, submission, underwriter, line=Line(line), code=codes[0], selected=False, reason="r1"
    )
    actions.adjust_endorsements(
        db, submission, underwriter, line=Line(line), code=extra, selected=True, reason="r2"
    )
    db.flush()
    response = client.post(
        f"/api/submissions/{submission.id}/endorsements/run-again", headers=sign_in("priya")
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["newly_recommended"] == [] and body["no_longer_recommended"] == []
    assert {c["code"] for c in body["kept"]} == {codes[0], extra}
    assert _selected(db, submission)[line] == (set(codes) - {codes[0]}) | {extra}


def test_a_changed_fact_names_the_endorsement_selection(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    submission = _in_review(db)[0]
    fact = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.subject_type == "insured",
            Fact.field == "sic_code",
        )
    ).first()
    assert fact is not None
    fact.value = "0000"
    db.flush()
    flagged = [
        a for a in submission.attention if a.get("decision") == DecisionKind.ENDORSEMENT_SELECTION
    ]
    assert flagged, "a person is told the endorsement selection may no longer hold"
    # Nothing is reversed: the selection stands until a person runs it again.
    assert _selected(db, submission)
    endorsements.run_again(db, submission, person(RoleKey.UNDERWRITER))
    assert not [
        a for a in submission.attention if a.get("decision") == DecisionKind.ENDORSEMENT_SELECTION
    ]


# -- versions ---------------------------------------------------------------------------------


def test_a_draft_version_changes_nothing_until_approved(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    approver = person(RoleKey.CONFIGURATION_APPROVER)
    underwriter = person(RoleKey.UNDERWRITER)
    first, second = (
        db.scalars(
            select(Submission)
            .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
            .where(
                Submission.stage == Stage.TRIAGED,
                Score.state == ScoreState.SCORED,
                # A dropped line takes no endorsements (DP10).
                func.jsonb_array_length(Submission.dropped_lines) == 0,
            )
            .order_by(Submission.reference)
            .limit(2)
        )
    ).all()
    industry = industry_of(db, first)
    assert isinstance(industry, Industry)
    line = first.lines[0]
    grid = _grid()
    old = sorted(grid[(industry.key, line)], key=endorsements.code_order)[0]
    new = next(str(n) for n in range(1, 16) if str(n) not in grid[(industry.key, line)])

    version = load_rules_file(
        db,
        owner,
        ConfigKind.ENDORSEMENT_RULES,
        _changed_rules_file(industry.key, line, old, new),
        "changed.xlsx",
    )
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    submitted_round = approval.submit(db, owner, version)
    db.flush()
    triage_actions.move_to_review(db, first, underwriter)
    endorsements.recommend_on_review(db, first)
    assert _selected(db, first)[line] == grid[(industry.key, line)], "submitted is not approved"

    approval.approve(db, approver, version, expected_round=submitted_round.round)
    db.flush()
    triage_actions.move_to_review(db, second, underwriter)
    endorsements.recommend_on_review(db, second)
    second_industry = industry_of(db, second)
    assert isinstance(second_industry, Industry)
    for second_line in second.lines:
        # A line the grid recommends nothing for (N/A for the class) has no entry.
        expected = set(grid.get((second_industry.key, second_line), []))
        if (second_industry.key, second_line) == (industry.key, line):
            expected = (expected - {old}) | {new}
        assert _selected(db, second)[second_line] == expected
    # The first keeps its run until a person asks for it again; then it gets the new one.
    rerun = endorsements.run_again(db, first, underwriter)
    assert rerun.version_number == version.number
    assert [c.code for c in rerun.newly_recommended] == [new]
    assert [c.code for c in rerun.no_longer_recommended] == [old]
    assert _selected(db, first)[line] == (grid[(industry.key, line)] - {old}) | {new}


def test_the_cuo_grid_shows_the_current_version_by_industry_type_and_line(
    client: TestClient, sign_in: SignIn
) -> None:
    body = client.get("/api/handoff/endorsement-rules", headers=sign_in("margarethe")).json()
    assert body["version_number"] == 1 and body["version_status"] == "approved"
    assert len(body["rows"]) == 15 and body["other_rules"] == 0
    assert all(len(c["codes"]) == 3 for row in body["rows"] for c in row["cells"])
    assert [e["code"] for e in body["catalogue"]] == [str(n) for n in range(1, 16)]
    assert all(e["title"] is None for e in body["catalogue"])
    assert client.get("/api/handoff/endorsement-rules", headers=sign_in("priya")).status_code == 403


# -- the hand-off -----------------------------------------------------------------------------


def test_the_hand_off_is_logged_with_its_endorsement_set(
    client: TestClient, sign_in: SignIn, db: Session, assign_to: Assign
) -> None:
    submission = _in_review(db)[0]
    assign_to(submission, "priya")
    chosen = endorsements.selected_set(db, submission)
    response = client.post(
        f"/api/submissions/{submission.id}/hand-off",
        headers=sign_in("priya"),
        json={"note": "Clean risk"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "ready_for_rating"
    assert {a["name"] for a in response.json()["allowed_actions"]} >= {"record_outcome"}
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "handoff.handed_off",
        )
    ).one()
    priya = db.scalars(select(User).where(User.email.startswith("priya"))).one()
    assert event.actor_user_id == priya.id and event.details["endorsements"] == chosen
    bases = {
        b.decision: b
        for b in db.scalars(
            select(DecisionBasis).where(
                DecisionBasis.submission_id == submission.id, DecisionBasis.current.is_(True)
            )
        )
    }
    assert bases[DecisionKind.HAND_OFF].decided_by_user_id == priya.id
    # The selection's basis is the one its recommendations recorded.
    assert DecisionKind.ENDORSEMENT_SELECTION in bases
    body = client.get(f"/api/submissions/{submission.id}/handoff", headers=sign_in("dexter")).json()
    assert body["handed_off"]["by"]["id"] == str(priya.id)
    assert body["handed_off"]["note"] == "Clean risk"
    # Handed off: no more adjusting, and not twice.
    again = client.post(
        f"/api/submissions/{submission.id}/hand-off", headers=sign_in("priya"), json={}
    )
    assert again.status_code == 409
    change = {"line": submission.lines[0], "endorsement_code": "1", "selected": True, "reason": "x"}
    url = f"/api/submissions/{submission.id}/endorsements"
    assert client.post(url, headers=sign_in("priya"), json=change).status_code == 409


def test_nothing_about_rating_inputs_blocks_the_hand_off(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    """A submission sent on without its SIC code, with no recommendations, is handed off."""
    submission = _triaged(db, ScoreState.NEEDS_INFORMATION)
    triage_actions.send_on_to_review(
        db, submission, person(RoleKey.UNDERWRITING_MANAGER), "Rated on the phone details"
    )
    endorsements.recommend_on_review(db, submission)
    actions.hand_off(db, submission, person(RoleKey.UNDERWRITER))
    assert submission.stage == Stage.READY_FOR_RATING
    assert not db.scalars(
        select(EndorsementSelection).where(EndorsementSelection.submission_id == submission.id)
    ).all()


def test_a_recommendation_that_names_no_line_is_not_dropped_silently(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    submission = _triaged(db, ScoreState.SCORED)
    industry = industry_of(db, submission)
    assert isinstance(industry, Industry)
    book = openpyxl.load_workbook(ENDORSEMENT_RULES)
    sheet = book["Rules"]
    header = [c.value for c in sheet[1]]
    col = {name: header.index(name) for name in ("Applies to", "Line", "Value 1")}
    row = next(r for r in sheet.iter_rows(min_row=2) if r[col["Value 1"]].value == industry.key)
    row[col["Applies to"]].value = "submission"
    row[col["Line"]].value = None
    out = io.BytesIO()
    book.save(out)
    version = load_rules_file(
        db, owner, ConfigKind.ENDORSEMENT_RULES, out.getvalue(), "no-line.xlsx"
    )
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    submitted_round = approval.submit(db, owner, version)
    approval.approve(
        db, person(RoleKey.CONFIGURATION_APPROVER), version, expected_round=submitted_round.round
    )
    db.flush()
    triage_actions.move_to_review(db, submission, person(RoleKey.UNDERWRITER))
    endorsements.recommend_on_review(db, submission)
    items = [a for a in submission.attention if a["code"] == endorsements.UNPLACED]
    assert len(items) == 1 and "a person decides" in items[0]["message"]


def test_the_hand_off_waits_for_the_first_recommendations(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    """Moved to review a moment ago, before the listener ran: the hand-off is refused."""
    submission = _triaged(db, ScoreState.SCORED)
    underwriter = person(RoleKey.UNDERWRITER)
    triage_actions.move_to_review(db, submission, underwriter)
    with pytest.raises(endorsements.Refused, match="have not run yet"):
        actions.hand_off(db, submission, underwriter)
    assert submission.stage == Stage.IN_REVIEW
    endorsements.recommend_on_review(db, submission)
    actions.hand_off(db, submission, underwriter)
    assert submission.stage == Stage.READY_FOR_RATING  # type: ignore[comparison-overlap]
