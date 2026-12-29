"""Triage end to end: the run on entering cleared, the seeded book, re-running when a fact
changes (under the triaged version) and re-scoring (under the current one), the
decisions and their reasons, the score settings and their approval, the profitability
table, and the Triage topic's answer."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from app import approval, decisions, listeners
from app.enums import (
    ActorType,
    ConfigKind,
    Decision,
    DecisionKind,
    EvaluationKind,
    EvaluationTrigger,
    FactStatus,
    ReplayScope,
    RoleKey,
    ScoreState,
    Stage,
    VersionOrigin,
    VersionStatus,
)
from app.models import (
    ActivityEvent,
    ConfigVersion,
    DecisionBasis,
    Fact,
    ProfitabilityLoad,
    Score,
    SicMapping,
    Submission,
    User,
)
from app.rules import versions
from app.rules.evaluate import current_evaluation
from app.rules.loader import load_rules_file
from app.triage import run
from app.triage import settings as score_settings
from app.triage.score import current_score
from app.workflow import moves
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_synth.inputs import APPETITE_RULES

SignIn = Callable[[str], dict[str, str]]
NUMBERS = ("points_prefer", "points_flag", "hit_ratio_k", "hit_ratio_min_quotes")
Assign = Callable[[Submission, str], None]


def _triaged(db: Session, state: ScoreState, deciding: str | None = None) -> Submission:
    """The first triaged submission in `state`; with `deciding`, assigned to that person,
    so they may decide on it whichever way the seed assigned the book."""
    conditions = [Submission.stage == Stage.TRIAGED, Score.state == state]
    found = db.scalars(
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .where(*conditions)
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    if deciding is not None:
        user = db.scalars(select(User).where(User.name.startswith(deciding.title()))).one()
        found.assigned_underwriter_id = user.id
        db.flush()
    return found


def _new_appetite_version(db: Session, person: Callable[[RoleKey], User]) -> ConfigVersion:
    """A second appetite version, loaded, confirmed, submitted and approved by two people."""
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = load_rules_file(
        db, owner, ConfigKind.APPETITE_RULES, APPETITE_RULES.read_bytes(), "again.xlsx"
    )
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    submitted_round = approval.submit(db, owner, version)
    approval.approve(
        db, person(RoleKey.CONFIGURATION_APPROVER), version, expected_round=submitted_round.round
    )
    db.flush()
    return version


# -- the seeded book ---------------------------------------------------------------------


def test_the_seed_triaged_the_cleared_book_through_triage(db: Session) -> None:
    triaged = db.scalars(
        select(Submission).where(
            Submission.reference.startswith("SUB-"),
            Submission.stage.in_((Stage.TRIAGED, Stage.IN_REVIEW, Stage.DECLINED)),
        )
    ).all()
    assert triaged
    for submission in triaged:
        score = current_score(db, submission)
        assert score is not None, submission.reference
        basis = db.scalar(
            select(DecisionBasis).where(
                DecisionBasis.submission_id == submission.id,
                DecisionBasis.decision == DecisionKind.TRIAGE,
                DecisionBasis.current.is_(True),
            )
        )
        assert basis is not None and basis.facts
    states = {current_score(db, s).state for s in triaged}  # type: ignore[union-attr]
    assert states == set(ScoreState), "the seeded book shows each of the three states"
    # The settings the seed approved are the first of structure 2, through two people.
    current = score_settings.current(db, triaged[0].organisation_id)
    assert current is not None and current.structure == 2
    assert [(c.key.value, c.on, c.weight) for c in current.components if c.on] == [
        ("flags", True, Decimal(100))
    ]
    assert current.tier_values == {"preferred": 3, "considered": 2, "undesirable": 1}
    assert {current_score(db, s).structure for s in triaged} == {2}  # type: ignore[union-attr]
    load = db.scalars(select(ProfitabilityLoad).where(ProfitabilityLoad.is_current)).one()
    assert load.synthetic and load.row_count > 0


def test_nothing_is_declined_except_by_a_person(db: Session) -> None:
    declines = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.action == "submission.stage_changed",
            ActivityEvent.details["to_stage"].astext == "declined",
        )
    ).all()
    assert declines, "the seed declines a few, as a person"
    for event in declines:
        assert event.actor_type == ActorType.USER
        assert event.details.get("reason"), "a decline carries its reason"


# -- the run on entering cleared -------------------------------------------------------------


def _cleared(db: Session) -> Submission:
    """A seeded triaged submission put back to cleared, with no score."""
    submission = _triaged(db, ScoreState.SCORED)
    for score in db.scalars(select(Score).where(Score.submission_id == submission.id)):
        score.is_current = False
    submission.stage = Stage.CLEARED
    db.flush()
    return submission


def test_the_listener_triages_on_entering_cleared_and_runs_once(db: Session) -> None:
    submission = _cleared(db)
    run.on_stage(db, submission, moves.Move(Stage.EXTRACTED, Stage.CLEARED))
    assert submission.stage == Stage.TRIAGED
    score = current_score(db, submission)
    assert score is not None
    events = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == submission.id, ActivityEvent.action == "triage.scored"
        )
    ).all()
    assert events[-1].actor_label == "Triage"
    # Safe to run again: it does only what is missing.
    run.on_stage(db, submission, moves.Move(Stage.EXTRACTED, Stage.CLEARED))
    assert current_score(db, submission).id == score.id  # type: ignore[union-attr]


def test_without_approved_settings_triage_waits_and_says_so(db: Session) -> None:
    submission = _cleared(db)
    for version in db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.SCORE_SETTINGS,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ):
        version.status = VersionStatus.SUPERSEDED
    db.flush()
    assert run.triage(db, submission) is None
    assert submission.stage == Stage.CLEARED
    assert [a["code"] for a in submission.attention if a["code"] == run.WAITING] == [run.WAITING]
    with pytest.raises(run.NotReady):
        run.rescore_all(db, submission.organisation_id)


# -- re-running and re-scoring ------------------------------------------------------------------


def test_a_changed_fact_reruns_under_the_triaged_version_and_rescore_moves_on(
    client: TestClient, sign_in: SignIn, db: Session, person: Callable[[RoleKey], User]
) -> None:
    submission = _triaged(db, ScoreState.NEEDS_INFORMATION)
    triaged_under = current_evaluation(db, submission, EvaluationKind.APPETITE_RULES)
    assert triaged_under is not None
    newer = _new_appetite_version(db, person)

    # A person enters the missing SIC code: triage runs again under the triaged version.
    code = db.scalars(
        select(SicMapping.sic_code)
        .where(SicMapping.version_id == triaged_under.version_id)
        .order_by(SicMapping.sic_code)
        .limit(1)
    ).one()
    response = client.post(
        f"/api/submissions/{submission.id}/values",
        headers=sign_in("priya"),
        json={"path": "insured.sic_code", "value": code},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["score"]["state"] in ("scored", "decline_suggested")
    assert body["appetite_is_current"] is False
    rerun = current_evaluation(db, submission, EvaluationKind.APPETITE_RULES)
    assert rerun is not None
    assert (rerun.version_id, rerun.trigger) == (
        triaged_under.version_id,
        EvaluationTrigger.FACT_CHANGED,
    )
    assert body["earlier"][0]["state"] == "needs_information"

    # The listener that follows finds the score already rests on the new value.
    fact = db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.field == "sic_code")
    ).one()
    change = decisions.FactChange(
        "insured", submission.insured_id, "sic_code", None, fact.value, str(fact.status), True
    )
    before = current_score(db, submission)
    run.on_facts(db, submission, [change])
    assert current_score(db, submission).id == before.id  # type: ignore[union-attr]

    # Re-scoring moves it to the current version.
    response = client.post(
        f"/api/submissions/{submission.id}/triage/rescore", headers=sign_in("constance")
    )
    assert response.status_code == 200, response.text
    rescored = current_evaluation(db, submission, EvaluationKind.APPETITE_RULES)
    assert rescored is not None
    assert (rescored.version_id, rescored.trigger) == (newer.id, EvaluationTrigger.RESCORE)
    assert response.json()["appetite_is_current"] is True


def test_confirming_a_value_reruns_so_reasons_show_confirmed(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    submission = _triaged(db, ScoreState.SCORED)
    before = current_score(db, submission)
    assert before is not None
    # The SIC code fact the rules read (an insured may hold more than one).
    read_id = next(
        f["fact_id"]
        for line in before.factors["lines"]
        for rule in line["rules"]
        for f in rule["facts"]
        if f["field"] == "sic_code"
    )
    fact = db.get(Fact, uuid.UUID(read_id))
    assert fact is not None and fact.status == FactStatus.PROPOSED
    reviewer = person(RoleKey.UNDERWRITER)
    fact.status = FactStatus.CONFIRMED
    fact.reviewed_by_user_id = reviewer.id
    fact.reviewed_at = datetime.now(UTC)
    db.flush()
    change = decisions.FactChange(
        "insured", submission.insured_id, "sic_code", fact.value, fact.value, "confirmed", False
    )
    run.on_facts(db, submission, [change])
    after = current_score(db, submission)
    assert after is not None and before is not None and after.id != before.id
    # P19: a confirmation that leaves the value as it was raises no attention item.
    assert not [a for a in submission.attention if a["code"] == "decision_may_not_hold"]
    read = [
        f
        for line in after.factors["lines"]
        for rule in line["rules"]
        for f in rule["facts"]
        if f["field"] == "sic_code"
    ]
    assert read and {f["status"] for f in read} == {"confirmed"}


def test_an_unrelated_fact_does_not_rerun(db: Session) -> None:
    submission = _triaged(db, ScoreState.SCORED)
    before = current_score(db, submission)
    change = decisions.FactChange(
        "submission", submission.id, "prior_carrier", None, "Other Mutual", "proposed", True
    )
    run.on_facts(db, submission, [change])
    assert current_score(db, submission).id == before.id  # type: ignore[union-attr]


def test_the_fact_listener_is_registered_and_runs_after_a_commit(db: Session) -> None:
    assert "app.triage.run:on_facts" in decisions.FACT_LISTENERS
    from app.workflow import STAGE_LISTENERS

    assert "app.triage.run:on_stage" in STAGE_LISTENERS
    assert listeners.resolve("app.triage.run:on_facts") is run.on_facts


# -- the decisions -------------------------------------------------------------------------------


def _act(
    client: TestClient,
    headers: dict[str, str],
    submission: Submission,
    path: str,
    body: dict[str, Any] | None = None,
) -> Any:
    return client.post(f"/api/submissions/{submission.id}/{path}", headers=headers, json=body or {})


def test_moving_on_to_review(client: TestClient, sign_in: SignIn, db: Session) -> None:
    submission = _triaged(db, ScoreState.SCORED, deciding="priya")
    response = _act(client, sign_in("priya"), submission, "triage/move-to-review", {"note": None})
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "in_review"


def test_a_submission_that_needs_information_cannot_simply_move_on(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _triaged(db, ScoreState.NEEDS_INFORMATION)
    refused = _act(client, sign_in("priya"), submission, "triage/move-to-review")
    assert refused.status_code == 409
    # A manager sends it on, with a reason, which is logged.
    no_reason = _act(client, sign_in("constance"), submission, "triage/send-on", {"reason": " "})
    assert no_reason.status_code == 409
    sent = _act(
        client,
        sign_in("constance"),
        submission,
        "triage/send-on",
        {"reason": "Broker confirmed the class by phone"},
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["stage"] == "in_review"
    event = db.scalars(
        select(ActivityEvent)
        .where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "submission.stage_changed",
        )
        .order_by(ActivityEvent.occurred_at.desc())
    ).first()
    assert event is not None and "Broker confirmed the class by phone" in event.summary


@pytest.mark.parametrize("path", ["triage/decline", "withdraw"])
def test_decline_and_withdraw_need_a_reason_and_log_it(
    client: TestClient, sign_in: SignIn, db: Session, path: str, assign_to: Assign
) -> None:
    submission = _triaged(db, ScoreState.DECLINE_SUGGESTED)
    assign_to(submission, "priya")
    headers = sign_in("priya")
    assert _act(client, headers, submission, path).status_code == 422
    assert _act(client, headers, submission, path, {"reason": "   "}).status_code == 409
    done = _act(client, headers, submission, path, {"reason": "Outside appetite for this class"})
    assert done.status_code == 200, done.text
    assert done.json()["stage"] == ("declined" if path == "triage/decline" else "withdrawn")
    event = db.scalars(
        select(ActivityEvent)
        .where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "submission.stage_changed",
        )
        .order_by(ActivityEvent.occurred_at.desc())
    ).first()
    assert event is not None
    assert event.details["reason"] == "Outside appetite for this class"
    assert event.actor_user_id is not None


def test_a_decline_suggested_submission_stays_in_to_work_until_a_person_decides(
    client: TestClient, sign_in: SignIn, db: Session, assign_to: Assign
) -> None:
    submission = _triaged(db, ScoreState.DECLINE_SUGGESTED)
    assert submission.stage == Stage.TRIAGED
    assign_to(submission, "priya")
    detail = client.get(f"/api/submissions/{submission.id}", headers=sign_in("priya")).json()
    names = {a["name"]: a for a in detail["allowed_actions"]}
    assert names["decline"]["allowed"] and names["move_to_review"]["allowed"]
    assert names["decline"]["needs_person"] is True


# -- the Triage topic ------------------------------------------------------------------------------


def test_the_triage_topic_answers_the_three_readings_apart(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _triaged(db, ScoreState.SCORED)
    body = client.get(f"/api/submissions/{submission.id}/triage", headers=sign_in("priya")).json()
    score = body["score"]
    assert score["state"] == "scored" and score["value"] is not None
    assert (body["structure"], score["structure"], body["earlier_structure"]) == (2, 2, None)
    assert [c["key"] for c in score["components"]] == [
        "flags",
        "hit_ratio",
        "likelihood_to_bind",
        "profitability",
    ]
    assert "factors" not in score
    assert score["reasons"]
    assert {line["line"] for line in body["lines"]} == set(submission.lines)
    for line in body["lines"]:
        assert line["tier"] in ("preferred", "considered", "undesirable", "na", "none")
        assert "profitability" not in line
    assert body["tier"]["word"] in ("Preferred", "Considered", "Undesirable", "N/A", "Unknown")
    assert body["tier"]["words"]
    assert body["flags"]["start"] == "50.00" and body["flags"]["words"]
    likelihood_to_bind = body["likelihood_to_bind"]
    assert likelihood_to_bind["level_words"] and likelihood_to_bind["words"]
    assert likelihood_to_bind["hit_ratio"]["quotes"] >= 0
    assert "likelihood" not in body and "profitability_synthetic" not in body
    assert body["how_worked_out"] and "three readings" in body["how_worked_out"][0].lower()
    assert body["appetite_version"] and body["settings_version"]
    assert body["facts_read"]


@pytest.mark.parametrize("minimum", [17, None])
def test_triage_shows_the_quote_minimum_kept_with_the_score(
    client: TestClient, sign_in: SignIn, db: Session, minimum: int | None
) -> None:
    submission = _triaged(db, ScoreState.SCORED)
    score = current_score(db, submission)
    assert score is not None
    likelihood = dict(score.factors["likelihood_to_bind"])
    if minimum is None:
        del likelihood["min_quotes"]
    else:
        likelihood["min_quotes"] = minimum
    score.factors = {**score.factors, "likelihood_to_bind": likelihood}
    db.flush()

    body = client.get(f"/api/submissions/{submission.id}/triage", headers=sign_in("priya")).json()
    assert body["likelihood_to_bind"]["min_quotes"] == minimum


def test_needs_information_offers_the_missing_value(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _triaged(db, ScoreState.NEEDS_INFORMATION)
    body = client.get(f"/api/submissions/{submission.id}/triage", headers=sign_in("priya")).json()
    assert body["score"]["value"] is None
    assert body["missing"] and body["missing"][0]["blocks_decline"]
    assert "insured.sic_code" in [e["path"] for e in body["enterable"]]


def test_feedback_on_a_score_is_shown_back_to_the_person(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _triaged(db, ScoreState.SCORED)
    headers = sign_in("priya")
    score_id = client.get(f"/api/submissions/{submission.id}/triage", headers=headers).json()[
        "score"
    ]["id"]
    given = client.put(
        "/api/feedback",
        headers=headers,
        json={"subject_type": "score", "subject_id": score_id, "verdict": "down"},
    )
    assert given.status_code == 200
    body = client.get(f"/api/submissions/{submission.id}/triage", headers=headers).json()
    assert body["my_feedback"] == "down"
    # Feedback changes nothing by itself.
    assert body["score"]["id"] == score_id


# -- the score settings ----------------------------------------------------------------------------


def test_a_settings_draft_changes_no_score_until_approved_and_rescored(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    owner, approver = sign_in("margarethe"), sign_in("silas")
    submission = _triaged(db, ScoreState.SCORED)
    before = current_score(db, submission)
    assert before is not None

    started = client.post("/api/triage/settings", headers=owner)
    assert started.status_code == 201, started.text
    draft = started.json()["waiting"]
    assert draft["version"]["status"] == "draft"
    held = draft["settings"]
    numbers = {
        **{k: held[k] for k in NUMBERS},
        "tier_values": held["tier_values"],
        "components": [
            {"key": c["key"], "on": c["key"] in ("flags", "hit_ratio"),
             "weight": {"flags": "70", "hit_ratio": "30"}.get(c["key"], "0")}
            for c in held["components"]
        ],
    }  # fmt: skip
    edited = client.put(
        f"/api/triage/settings/{draft['version']['id']}", headers=owner, json=numbers
    )
    assert edited.status_code == 200, edited.text
    ticked = {
        c["key"]: c["weight"] for c in edited.json()["waiting"]["settings"]["components"] if c["on"]
    }
    assert ticked == {"flags": "70.00", "hit_ratio": "30.00"}
    # A second draft is refused while one waits.
    assert client.post("/api/triage/settings", headers=owner).status_code == 409

    # A draft changes nothing.
    assert current_score(db, submission).id == before.id  # type: ignore[union-attr]

    version_id = draft["version"]["id"]
    # Not before a replay of the numbers it holds (depth contract T15).
    early = client.post(
        f"/api/config/versions/{version_id}/submit", headers=owner, json={"note": "Ticked"}
    )
    assert early.status_code == 409 and "replay it first" in early.json()["detail"]
    from app.triage import replay

    org = db.get_one(ConfigVersion, uuid.UUID(version_id)).organisation_id
    replay.execute(
        db,
        replay.start(
            db, None, org, {ConfigKind.SCORE_SETTINGS.value: version_id}, ReplayScope.OPEN_BOOK
        ),
    )
    db.commit()
    submitted = client.post(
        f"/api/config/versions/{version_id}/submit", headers=owner, json={"note": "Ticked"}
    )
    assert submitted.status_code == 200, submitted.text
    # A submitted version cannot change, and the person who submitted cannot approve.
    assert (
        client.put(f"/api/triage/settings/{version_id}", headers=owner, json=numbers).status_code
        == 409
    )
    approved = client.post(
        f"/api/config/versions/{version_id}/approve",
        headers=approver,
        json={"round": submitted.json()["approvals"][-1]["round"]},
    )
    assert approved.status_code == 200, approved.text

    # Approved, it still changes no score until the submissions are re-scored.
    assert current_score(db, submission).id == before.id  # type: ignore[union-attr]
    rescored = client.post("/api/triage/rescore", headers=sign_in("constance"))
    assert rescored.status_code == 200, rescored.text
    assert rescored.json()["rescored"] > 0
    after = current_score(db, submission)
    assert after is not None and str(after.settings_version_id) == version_id
    parts = {c["key"]: c for c in after.factors["components"] if c["on"]}
    expected = (
        Decimal(parts["flags"]["counts_as"]) * 70 + Decimal(parts["hit_ratio"]["counts_as"]) * 30
    ) / 100
    assert after.value == expected.quantize(Decimal("0.01"))


def test_settings_are_checked(client: TestClient, sign_in: SignIn) -> None:
    owner = sign_in("margarethe")
    draft = client.post("/api/triage/settings", headers=owner).json()["waiting"]
    held = draft["settings"]
    bad = {
        **{k: held[k] for k in NUMBERS},
        "tier_values": {"preferred": "1", "considered": "2", "undesirable": "3"},
        "components": [
            {"key": "flags", "on": False, "weight": "100"},
            {"key": "hit_ratio", "on": True, "weight": "50"},
            {"key": "likelihood_to_bind", "on": True, "weight": "10"},
        ],
    }  # fmt: skip
    response = client.put(f"/api/triage/settings/{draft['version']['id']}", headers=owner, json=bad)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "the flag score is always ticked" in detail
    assert "likelihood to bind is not available yet" in detail
    assert "cannot both be ticked" in detail
    assert "Preferred must have the highest value" in detail


def test_the_seeded_settings_were_approved_by_someone_else(db: Session) -> None:
    version = db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.SCORE_SETTINGS,
            ConfigVersion.origin == VersionOrigin.SEED,
        )
    ).one()
    assert version.status == VersionStatus.APPROVED
    rounds = approval.pending(db, version)
    assert rounds is None
    from app.models import Approval

    decided = db.scalars(select(Approval).where(Approval.version_id == version.id)).one()
    assert decided.submitted_by_user_id != decided.decided_by_user_id


# -- the profitability table ----------------------------------------------------------------------


def test_loading_the_profitability_table(client: TestClient, sign_in: SignIn, db: Session) -> None:
    owner = sign_in("margarethe")
    bad = "line,state,industry_type,tier,note\nboats,Texas,,2,x\n"
    refused = client.post(
        "/api/triage/profitability", headers=owner, files={"file": ("bad.csv", bad, "text/csv")}
    )
    assert refused.status_code == 422
    assert "line 'boats'" in refused.text and "state 'TEXAS'" in refused.text
    good = "line,state,industry_type,tier,note\ngeneral_liability,TX,hvac,2,Ours\n"
    loaded = client.post(
        "/api/triage/profitability",
        headers=owner,
        files={"file": ("ours.csv", good, "text/csv")},
        data={"synthetic": "false"},
    )
    assert loaded.status_code == 201, loaded.text
    assert (loaded.json()["row_count"], loaded.json()["synthetic"]) == (1, False)
    page = client.get("/api/triage/profitability", headers=sign_in("constance")).json()
    assert page["total"] == 1 and page["items"][0]["industry_type_key"] == "hvac"
    loads = client.get("/api/triage/profitability/loads", headers=owner).json()["loads"]
    assert [x["is_current"] for x in loads][:2] == [True, False]
    assert (
        db.scalar(
            select(func.count())
            .select_from(ActivityEvent)
            .where(
                ActivityEvent.action == "profitability.loaded",
                ActivityEvent.actor_user_id.is_not(None),
            )
        )
        == 1
    )


def test_the_profitability_table_is_searched_and_paged_by_the_api(
    client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("constance")
    page = client.get(
        "/api/triage/profitability",
        headers=headers,
        params={"line": "excess", "state": "tx", "page_size": 5},
    ).json()
    assert page["load"]["synthetic"] is True
    assert len(page["items"]) <= 5
    assert {(r["line"], r["state"]) for r in page["items"]} == {("excess", "TX")}
    hvac = client.get("/api/triage/profitability", headers=headers, params={"q": "hvac"}).json()
    assert hvac["total"] > 0
    assert all(r["industry_type_key"] == "hvac" for r in hvac["items"])


def test_confirming_a_governing_state_reruns(db: Session) -> None:
    """A value no rule result lists (a line's governing state) re-runs when confirmed."""
    submission = _triaged(db, ScoreState.SCORED)
    line = submission.lines[0]
    field = f"requested_coverage.{line}.governing_state"
    fact = db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.field == field)
    ).first()
    assert fact is not None
    before = current_score(db, submission)
    change = decisions.FactChange(
        "submission", submission.id, field, fact.value, fact.value, "confirmed", False
    )
    run.on_facts(db, submission, [change])
    assert current_score(db, submission).id != before.id  # type: ignore[union-attr]


def test_a_missing_line_value_can_be_entered_on_its_line(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    """A rule on a line's limit that cannot be evaluated offers that line's own field."""
    submission = _triaged(db, ScoreState.SCORED)
    line = submission.lines[0]
    score = current_score(db, submission)
    assert score is not None
    factors = dict(score.factors)
    factors["unevaluated"] = [
        {
            "rule_id": str(submission.id),
            "name": "Big limits",
            "outcome": "flag",
            "word": "Caution",
            "line": line,
            "missing_fields": ["limit_requested"],
        }
    ]
    factors["missing"] = [
        {
            "field": "limit_requested",
            "label": "Limit requested",
            "rules": 1,
            "blocks_decline": False,
        }
    ]
    coverage = {k: dict(v) for k, v in submission.requested_coverage.items()}
    from app.enums import Line
    from app.rules.catalogue import LIMIT_REQUESTED

    name = LIMIT_REQUESTED[Line(line)].rsplit(".", 1)[1] if Line(line) in LIMIT_REQUESTED else None
    if name is None:
        pytest.skip("the first line has no requested limit")
    coverage[line].pop(name, None)
    submission.requested_coverage = coverage
    score.factors = factors
    db.flush()
    body = client.get(f"/api/submissions/{submission.id}/triage", headers=sign_in("priya")).json()
    assert f"coverage.{line}.{name}" in [e["path"] for e in body["enterable"]]
