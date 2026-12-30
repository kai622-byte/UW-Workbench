"""Confirming or correcting a value works out the score before it answers: what a click on
the review screen shows as changed is there when the answer is, and a score that cannot be
worked out never takes the person's value with it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from app import decisions, listeners
from app.enums import FactStatus, ScoreState, Stage
from app.models import ActivityEvent, Fact, Score, SicMapping, Submission
from app.triage import run
from app.triage.score import current_score
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_handoff import _in_review, _selected
from test_outcomes import today
from test_ownership import _email_on, _user, email
from test_playbook import _read
from test_playbook import planted as planted
from test_playbook import stand_in as stand_in
from test_triage import _triaged
from test_triage_depth import _triaged as _with_lines

SignIn = Callable[[str], dict[str, str]]


@pytest.fixture
def scored(db: Session) -> Submission:
    """A scored submission whose SIC code, which the rules read, no person has looked at."""
    found = db.scalars(
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .join(Fact, (Fact.submission_id == Submission.id) & (Fact.field == "sic_code"))
        .where(Submission.stage == Stage.TRIAGED, Score.state == ScoreState.SCORED)
        .where(Fact.status == FactStatus.PROPOSED)
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    return found


def _sic(db: Session, submission: Submission) -> Fact:
    return db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.field == "sic_code")
    ).one()


def _other_code(db: Session, fact: Fact) -> str:
    return db.scalars(
        select(SicMapping.sic_code)
        .where(SicMapping.sic_code != str(fact.value))
        .order_by(SicMapping.sic_code)
        .limit(1)
    ).one()


def _scorings(db: Session, submission: Submission) -> int:
    return (
        db.scalar(
            select(func.count()).where(
                ActivityEvent.submission_id == submission.id,
                ActivityEvent.action == "triage.scored",
            )
        )
        or 0
    )


def _review(client: TestClient, headers: dict[str, str], fact: Fact, code: str | None) -> Any:
    if code is None:
        return client.post(f"/api/facts/{fact.id}/confirm", headers=headers)
    body = {"value": code, "reason": "The broker gave another code"}
    return client.post(f"/api/facts/{fact.id}/override", headers=headers, json=body)


@pytest.mark.parametrize("correcting", [False, True])
def test_the_answer_to_a_reviewed_value_comes_with_its_score(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission, correcting: bool
) -> None:
    headers, fact = sign_in("priya"), _sic(db, scored)
    before, scorings = current_score(db, scored), _scorings(db, scored)
    assert before is not None
    # No listener runs in a test: what the next read holds was there with the answer.
    answer = _review(client, headers, fact, _other_code(db, fact) if correcting else None)
    assert answer.status_code == 200, answer.text
    after = client.get(f"/api/submissions/{scored.id}/triage", headers=headers).json()
    assert after["score"]["id"] != str(before.id)
    assert after["earlier"][0]["id"] == str(before.id)
    assert answer.json()["score_failed"] is False
    assert _scorings(db, scored) == scorings + 1

    # The listener that follows the commit finds nothing left to do.
    now = current_score(db, scored)
    change = decisions.FactChange(
        "insured", scored.insured_id, "sic_code", None, fact.value, str(fact.status), correcting
    )
    run.on_facts(db, scored, [change])
    assert current_score(db, scored).id == now.id  # type: ignore[union-attr]


def test_several_values_confirmed_at_once_are_scored_once(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    scorings = _scorings(db, scored)
    proposed = db.scalars(
        select(Fact).where(Fact.submission_id == scored.id, Fact.status == FactStatus.PROPOSED)
    ).all()
    ids = [f.id for f in proposed]
    body = {"fact_ids": [str(i) for i in ids]}
    url = f"/api/submissions/{scored.id}/facts/confirm"
    answer = client.post(url, headers=sign_in("priya"), json=body)
    assert answer.status_code == 200, answer.text
    assert answer.json()["counts"]["proposed"] == 0
    assert _scorings(db, scored) == scorings + 1
    assert answer.json()["score_failed"] is False

    # Another window can still show the set the person just confirmed.
    again = client.post(url, headers=sign_in("priya"), json=body)
    assert again.status_code == 200, again.text
    assert again.json()["score_failed"] is False
    assert _scorings(db, scored) == scorings + 1


@pytest.mark.parametrize("all_values", [False, True])
@pytest.mark.parametrize("failed", [False, True])
def test_only_this_reviews_scoring_is_consumed_on_success_and_retried_once_on_failure(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission,
    monkeypatch: pytest.MonkeyPatch, all_values: bool, failed: bool,
) -> None:  # fmt: skip
    before, count = current_score(db, scored), _scorings(db, scored)
    assert before is not None
    headers = sign_in("priya")
    proposed = db.scalars(
        select(Fact).where(Fact.submission_id == scored.id, Fact.status == FactStatus.PROPOSED)
    ).all()
    # No rule result reports every vehicle or exposure status. Replaying the listener
    # for one of these after the review would produce a second, identical score.
    one = next(f for f in proposed if f.subject_type in {"vehicle", "exposure", "building"})
    facts = proposed if all_values else [one]
    target = "app.triage.run:on_facts"
    other = db.scalars(
        select(Submission)
        .where(Submission.stage == Stage.TRIAGED, Submission.id != scored.id)
        .order_by(Submission.reference)
    ).first()
    assert other
    earlier = [
        listeners.Pending(
            target,
            sub.id,
            sub.organisation_id,
            [
                decisions.FactChange(
                    "insured", sub.insured_id, "sic_code", None, "other", "confirmed", True
                )
            ],
        )
        for sub in (scored, other)
    ]
    queued: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "run", queued.append)
    listeners.queue(db, earlier)
    during: list[listeners.Pending] = []
    on_facts = run.on_facts

    def score(db: Session, submission: Submission, changes: list[decisions.FactChange]) -> None:
        # Even work queued during the save can belong to another file or another field.
        during.extend(
            [listeners.Pending(target, other.id, other.organisation_id, changes), earlier[0]]
        )
        listeners.queue(db, during)
        on_facts(db, submission, changes)

    with monkeypatch.context() as m:
        if failed:

            def fail(*args: Any, **kwargs: Any) -> None:
                raise ValueError("cannot score now")

            m.setattr(run, "rerun_kept", fail)
        else:
            m.setattr(run, "on_facts", score)
        answer = client.post(
            f"/api/submissions/{scored.id}/facts/confirm",
            headers=headers,
            json={"fact_ids": [str(f.id) for f in facts]},
        )
    assert answer.status_code == 200, answer.text
    assert answer.json()["score_failed"] is failed
    db.commit()
    assert queued[:2] == earlier
    assert {q.target for q in queued[2:] if q.target != target} == set(decisions.FACT_LISTENERS) - {
        target
    }
    retry = [q for q in queued[2:] if q.target == target]
    if failed:
        assert len(retry) == 1
        run.on_facts(db, scored, retry[0].payload)
    else:
        assert retry == during
    assert _scorings(db, scored) == count + 1
    result = client.get(f"/api/submissions/{scored.id}/triage", headers=headers).json()
    assert result["earlier"][0]["id"] == str(before.id)
    run.on_facts(db, scored, queued[0].payload)
    assert _scorings(db, scored) == count + 2


@pytest.mark.parametrize("correcting", [False, True])
def test_a_score_that_fails_leaves_the_persons_value_and_says_so(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission,
    monkeypatch: pytest.MonkeyPatch, correcting: bool,
) -> None:  # fmt: skip
    headers, fact = sign_in("priya"), _sic(db, scored)
    before, scorings = current_score(db, scored), _scorings(db, scored)
    code = _other_code(db, fact) if correcting else None
    really = run.rerun_kept

    def halfway(*args: Any, **more: Any) -> None:
        really(*args, **more)
        raise RuntimeError("the score cannot be worked out")

    monkeypatch.setattr(run, "rerun_kept", halfway)
    answer = _review(client, headers, fact, code)
    assert answer.status_code == 200, answer.text
    assert answer.json()["score_failed"] is True
    db.expire_all()
    kept = db.get(Fact, fact.id)
    assert kept is not None
    assert kept.status == (FactStatus.OVERRIDDEN if correcting else FactStatus.CONFIRMED)
    assert code is None or kept.value == code
    # Nothing of the score that failed is left behind.
    assert current_score(db, scored).id == before.id  # type: ignore[union-attr]
    assert _scorings(db, scored) == scorings

    # After the commit the listener tries once more.
    monkeypatch.setattr(run, "rerun_kept", really)
    change = decisions.FactChange(
        "insured", scored.insured_id, "sic_code", None, kept.value, str(kept.status), correcting
    )
    run.on_facts(db, scored, [change])
    assert current_score(db, scored).id != before.id  # type: ignore[union-attr]


def test_a_value_reviewed_on_an_older_reading_of_the_file_changes_nothing(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    fact = _sic(db, scored)
    before, drawn = current_score(db, scored), str(scored.version)
    first = {**sign_in("priya"), "X-Submission-Version": drawn}
    assert _review(client, first, fact, None).status_code == 200
    after = current_score(db, scored)
    assert after.id != before.id  # type: ignore[union-attr]
    # A colleague whose page still shows the version before that click.
    second = {**sign_in("dexter"), "X-Submission-Version": drawn}
    refused = _review(client, second, fact, _other_code(db, fact))
    assert refused.status_code == 409 and refused.json()["code"] == "file_changed"
    db.expire_all()
    assert _sic(db, scored).status == FactStatus.CONFIRMED
    assert current_score(db, scored).id == after.id  # type: ignore[union-attr]


def test_the_activity_names_a_reviewed_value_as_the_screen_does(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    headers = sign_in("priya")
    building = db.scalars(
        select(Fact)
        .join(Submission, Submission.id == Fact.submission_id)
        .where(Fact.subject_type == "building", Fact.field == "construction_type")
        .where(Fact.status == FactStatus.PROPOSED, Submission.stage == Stage.TRIAGED)
        .order_by(Submission.reference, Fact.id)
        .limit(1)
    ).one()
    said = {}
    for fact in (_sic(db, scored), building):
        assert _review(client, headers, fact, None).status_code == 200
        said[fact.field] = db.scalars(
            select(ActivityEvent.summary).where(
                ActivityEvent.action == "fact.confirmed", ActivityEvent.subject_id == fact.id
            )
        ).one()
    assert said == {
        "sic_code": "Confirmed SIC code",
        "construction_type": "Confirmed Construction (building)",
    }


def test_the_activity_names_a_corrected_value(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    fact = _sic(db, scored)
    assert _review(client, sign_in("priya"), fact, _other_code(db, fact)).status_code == 200
    assert (
        db.scalars(
            select(ActivityEvent.summary).where(
                ActivityEvent.action == "fact.overridden", ActivityEvent.subject_id == fact.id
            )
        ).one()
        == "Corrected SIC code"
    )


# A person may lose the reply after the save. Activity is newest first and the order,
# actor and trigger distinguish the action from work it caused (web use-change.ts).
_SCORED = "triage.scored rules.evaluated rules.evaluated"


def _logged(
    client: TestClient,
    headers: dict[str, str],
    submission: Submission,
    route: str,
    expected: str,
    *,
    stage: str | None = None,
    **body: Any,
) -> None:
    base = f"/api/submissions/{submission.id}"

    def entries() -> list[dict[str, Any]]:
        answer = client.get(base + "/activity", headers=headers)
        assert answer.status_code == 200, answer.text
        rows: list[dict[str, Any]] = answer.json()
        return rows

    before = {e["id"] for e in entries()}
    name = client.get("/api/me", headers=headers).json()["name"]
    answer = client.post(
        route if route.startswith("/") else f"{base}/{route}", headers=headers, json=body
    )
    assert answer.status_code == 200, answer.text
    events = [e for e in entries() if e["id"] not in before]
    assert [e["action"] for e in events] == expected.split()
    for e in events:
        scoring = e["action"] in {"triage.scored", "rules.evaluated"}
        if scoring and "facts/" in route:
            assert e["actor_type"] == "system"
        else:
            assert (e["actor_type"], e["actor_name"]) == ("user", name)
        if scoring:
            again = route in {"triage/rescore", "endorsements/run-again"}
            assert e["details"]["trigger"] == ("rescore" if again else "fact_changed")
        if e["action"] == "submission.stage_changed":
            assert e["details"]["to_stage"] == stage
            if route == "outcomes":
                assert e["details"]["from_stage"] == "ready_for_rating"
        if e["action"] == "outcome.recorded":
            assert e["details"]["kind"] == body["kind"]
            assert e["details"]["occurred_on"] == body["occurred_on"]


def test_review_entries(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    headers = sign_in("priya")
    fact = _sic(db, scored)
    _logged(client, headers, scored, f"/api/facts/{fact.id}/confirm", f"{_SCORED} fact.confirmed")
    _logged(
        client,
        headers,
        scored,
        f"/api/facts/{fact.id}/override",
        f"{_SCORED} fact.overridden",
        value=_other_code(db, fact),
        reason="Broker correction",
    )
    ids = db.scalars(
        select(Fact.id).where(Fact.submission_id == scored.id, Fact.status == FactStatus.PROPOSED)
    ).all()
    _logged(
        client,
        headers,
        scored,
        "facts/confirm",
        f"{_SCORED} fact.confirmed",
        fact_ids=[str(i) for i in ids],
    )


def test_triage_entries(client: TestClient, sign_in: SignIn, db: Session) -> None:
    headers = sign_in("constance")
    missing = _triaged(db, ScoreState.NEEDS_INFORMATION)
    code = db.scalars(select(SicMapping.sic_code).order_by(SicMapping.sic_code)).first()
    _logged(
        client,
        headers,
        missing,
        "values",
        f"{_SCORED} fact.entered",
        path="insured.sic_code",
        value=code,
    )
    scored = _with_lines(db, lines=2, state=ScoreState.SCORED)
    line = scored.lines[0]
    _logged(
        client,
        headers,
        scored,
        "triage/drop-line",
        f"{_SCORED} submission.line_dropped",
        line=line,
        reason="Placed elsewhere",
    )
    _logged(
        client,
        headers,
        scored,
        "triage/restore-line",
        f"{_SCORED} submission.line_restored",
        line=line,
    )
    _logged(client, headers, scored, "triage/rescore", _SCORED)


@pytest.mark.parametrize("act", ["confirm", "dismiss"])
def test_flag_entries(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    planted: Submission,
    stand_in: Callable[..., Any],
    act: str,
) -> None:
    stand_in()
    flag = _read(db, planted)
    _logged(
        client,
        sign_in("priya"),
        planted,
        f"flags/{flag.id}/{act}",
        f"{_SCORED} flag.decided",
        reason="Different location",
    )


def test_assignment_entries(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    scored.assigned_underwriter_id = None
    _email_on(db, scored, forwarded_by=email(db, "priya"))
    _logged(client, sign_in("priya"), scored, "claim", "submission.assigned")
    _logged(
        client,
        sign_in("constance"),
        scored,
        "assign",
        "submission.assigned",
        underwriter_id=str(_user(db, "halima").id),
    )


def test_handoff_entries(client: TestClient, sign_in: SignIn, db: Session) -> None:
    s = _in_review(db)[0]
    h = sign_in("constance")
    line = s.lines[0]
    code = sorted(_selected(db, s)[line])[0]
    for selected, action in [
        (False, "handoff.endorsement_removed"),
        (True, "handoff.endorsement_added"),
    ]:
        _logged(
            client,
            h,
            s,
            "endorsements",
            action,
            line=line,
            endorsement_code=code,
            selected=selected,
            reason="Checked the location",
        )
    _logged(client, h, s, "endorsements/run-again", "handoff.recommended rules.evaluated")
    for party, started, ended in [
        ("broker", "submission.waiting_on_broker", "submission.broker_replied"),
        ("underwriter", "submission.waiting_on", "submission.waiting_ended"),
    ]:
        _logged(client, h, s, "waiting-on", started, party=party, thing="Plans")
        _logged(client, h, s, "waiting-on/clear", ended)
    _logged(
        client,
        h,
        s,
        "hand-off",
        "submission.stage_changed handoff.handed_off",
        stage="ready_for_rating",
    )
    _logged(
        client,
        h,
        s,
        "outcomes",
        "outcome.recorded",
        kind="quoted",
        occurred_on=today().isoformat(),
        premium="12500.75",
    )
    _logged(
        client,
        h,
        s,
        "outcomes",
        "submission.stage_changed outcome.recorded",
        stage="lost",
        kind="lost",
        occurred_on=today().isoformat(),
    )


@pytest.mark.parametrize(
    ("route", "stage"),
    [
        ("triage/move-to-review", "in_review"),
        ("triage/send-on", "in_review"),
        ("triage/decline", "declined"),
        ("withdraw", "withdrawn"),
    ],
)
def test_decision_entries(
    client: TestClient, sign_in: SignIn, db: Session, route: str, stage: str
) -> None:
    s = _triaged(
        db, ScoreState.NEEDS_INFORMATION if route == "triage/send-on" else ScoreState.SCORED
    )
    _logged(
        client,
        sign_in("constance"),
        s,
        route,
        "submission.stage_changed",
        stage=stage,
        reason="Broker confirmed the change",
    )


def test_earlier_work_classifies_each_kind_of_submission_activity() -> None:
    """Even a system entry can bear a person's name. Review new writers against the page."""
    import ast
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    page = (root / "web/src/pages/submission/results.test.tsx").read_text()
    cases = "".join(
        re.findall(r"const (?:personal|runs|omitted|automatic) = \[(.*?)\];", page, re.S)
    )
    covered = set(re.findall(r'"([a-z_]+\.[a-z_]+)"', cases))

    # These writers pass the name through a local helper or constant. Take the names
    # from that module, including both sides of conditional actions.
    indirect = {
        "agent/work": "agent(?=\\.run_)",
        "clearance/engine": "clearance|submission",
        "clearance/letters": "clearance",
        "clearance/sanctions": "sanctions",
        "clearance/window": "clearance",
        "facts": "fact",
        "guide/spotting": "flag|playbook",
        "handoff/outcomes": "outcome",
        "property/grades": "outside_data",
        "seed/intake": "submission",
        "triage/assignment": "submission",
        "triage/lines": "submission",
        "waiting": "submission",
        "workflow/clearance": "clearance",
    }
    app = root / "api/app"
    written: set[str] = set()
    for path in app.rglob("*.py"):
        module = path.relative_to(app).with_suffix("").as_posix()
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            kw = {item.arg: item.value for item in node.keywords}
            if (
                "action" not in kw
                or "submission_id" not in kw
                or ast.unparse(kw["submission_id"]) == "None"
                or not ast.unparse(node.func).endswith("record")
            ):
                continue
            action = kw["action"]
            if isinstance(action, ast.Constant | ast.IfExp):
                written.update(
                    n.value
                    for n in ast.walk(action)
                    if isinstance(n, ast.Constant) and isinstance(n.value, str)
                )
            else:
                names = indirect[module]
                written.update(
                    n.value
                    for n in ast.walk(tree)
                    if isinstance(n, ast.Constant)
                    and isinstance(n.value, str)
                    and re.fullmatch(rf"({names})\.[a-z_]+", n.value)
                )
    assert covered == written
