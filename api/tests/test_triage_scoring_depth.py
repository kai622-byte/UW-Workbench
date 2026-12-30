"""Triage's depth, part 2: playbook flags in the score, the likelihood
model, and replays. No live model: spotted flags are written here as the playbook's
reading would write them."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from functools import partial
from typing import Any

import pytest
from app import approval
from app.enums import (
    ConfigKind,
    Decision,
    Evidence,
    GuideNoteKind,
    ReplayScope,
    ReplayStatus,
    RoleKey,
    ScoreState,
    SpottedFlagStatus,
    Stage,
)
from app.models import (
    BindModel,
    ConfigMessage,
    ConfigVersion,
    Document,
    GuideNote,
    ReplayResult,
    ReplayRun,
    RuleEvaluation,
    Score,
    SpottedFlag,
    Submission,
    User,
)
from app.rules import versions
from app.rules.loader import load_rules_file
from app.triage import bind_model, replay, run
from app.triage import hit_ratio as hr
from app.triage import score as scoring
from app.triage import settings as score_settings
from app.triage.score import current_score
from closer_look.sent_again import odd, original, taken_back, twice
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_synth.inputs import LIKELIHOOD_MODEL, PLAYBOOK_FLAGS

Person = Callable[[RoleKey], User]
SignIn = Callable[[str], dict[str, str]]


def _approved_playbook(db: Session, person: Person) -> ConfigVersion:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = load_rules_file(
        db, owner, ConfigKind.PLAYBOOK, PLAYBOOK_FLAGS.read_bytes(), PLAYBOOK_FLAGS.name
    )
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    submitted_round = approval.submit(db, owner, version)
    approval.approve(
        db, person(RoleKey.CONFIGURATION_APPROVER), version, expected_round=submitted_round.round
    )
    db.flush()
    return version


def _with_documents(db: Session) -> Submission:
    return next(
        s
        for s in db.scalars(
            select(Submission)
            .where(Submission.stage.in_((Stage.TRIAGED, Stage.IN_REVIEW)))
            .order_by(Submission.reference)
        )
        if s.documents and current_score(db, s) is not None
    )


def _flag(
    db: Session,
    submission: Submission,
    version: ConfigVersion,
    passage_id: uuid.UUID,
    *,
    status: SpottedFlagStatus = SpottedFlagStatus.RECORDED,
    evidence: Evidence = Evidence.VERIFIED,
    decided_by: User | None = None,
) -> SpottedFlag:
    document: Document = submission.documents[0]
    flag = SpottedFlag(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        version_id=version.id,
        passage_id=passage_id,
        document_id=document.id,
        page=1,
        quote="words on the page",
        evidence=evidence,
        statement="Something the playbook says to look for",
        model="stand-in",
        prompt_version="playbook-spot-1",
        status=status,
        decided_by_user_id=decided_by.id if decided_by else None,
        decided_at=func.now() if decided_by else None,
        reason="Not what it seems" if status == SpottedFlagStatus.DISMISSED else None,
        is_current=True,
    )
    db.add(flag)
    db.flush()
    return flag


# -- playbook flags --------------------------------------------------------------------------


def test_a_playbook_passage_counts_once_and_says_whether_confirmed(
    db: Session, person: Person
) -> None:
    playbook = _approved_playbook(db, person)
    submission = _with_documents(db)
    run.rescore(db, submission)
    score = current_score(db, submission)
    assert score is not None and score.playbook_version_id == playbook.id
    looks = db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == playbook.id,
            GuideNote.kind == GuideNoteKind.LOOK_FOR,
            GuideNote.passage_id.is_not(None),
        )
    ).all()
    assert len(looks) >= 3, "the playbook has look-for passages"
    first, second, third = (n.passage_id for n in looks[:3])
    assert first and second and third
    # Two flags on one passage count once; a dismissed one and one whose quote was not
    # found count for nothing.
    _flag(db, submission, playbook, first)
    _flag(db, submission, playbook, first)
    _flag(db, submission, playbook, second, status=SpottedFlagStatus.DISMISSED,
          decided_by=person(RoleKey.UNDERWRITER))  # fmt: skip
    _flag(db, submission, playbook, third, evidence=Evidence.NOT_FOUND)
    run.rerun_kept(db, submission)
    score = current_score(db, submission)
    assert score is not None
    flags = {f["passage"]["id"]: f for f in score.factors["playbook_flags"] if f["passage"]}
    assert flags[str(first)]["counted"] and len(flags[str(first)]["spotted"]) == 2
    assert flags[str(first)]["confirmation"] == "not yet confirmed"
    assert not flags[str(second)]["counted"] and not flags[str(third)]["counted"]
    counted = [f["key"] for f in score.factors["playbook_flags"] if f["counted"]]
    assert counted.count(f"playbook:{first}") == 1
    assert f"playbook:{second}" not in counted and f"playbook:{third}" not in counted
    points = sum(Decimal(f["points"]) for f in score.factors["playbook_flags"] if f["counted"])
    assert Decimal(score.factors["flags"]["value"]) == max(Decimal(0), Decimal(50) + points)
    assert any("not yet confirmed" in r["text"] for r in score.factors["reasons"])
    # A person confirms one: the reason says who.
    flag = db.scalars(
        select(SpottedFlag).where(
            SpottedFlag.submission_id == submission.id, SpottedFlag.passage_id == first
        )
    ).first()
    assert flag is not None
    underwriter = person(RoleKey.UNDERWRITER)
    flag.status = SpottedFlagStatus.CONFIRMED
    flag.decided_by_user_id = underwriter.id
    flag.decided_at = func.now()
    db.flush()
    run.rerun_kept(db, submission)
    score = current_score(db, submission)
    assert score is not None
    assert any(f"confirmed by {underwriter.name}" in r["text"] for r in score.factors["reasons"])


def test_without_a_playbook_the_score_names_none_and_the_flag_score_is_50(db: Session) -> None:
    submission = _with_documents(db)
    score = current_score(db, submission)
    assert score is not None
    evaluation = db.get(RuleEvaluation, score.evaluation_id)
    settings = score_settings.current(db, submission.organisation_id)
    assert evaluation is not None and settings is not None
    worked = scoring.work_out(db, submission, evaluation, settings, playbook=None)
    assert worked.playbook_version_id is None and worked.factors["playbook_flags"] == []
    assert worked.factors["flags"]["value"] == "50.00"
    assert worked.factors["flags"]["words"].startswith("No playbook is approved")


# -- the likelihood model -------------------------------------------------------------------


def test_the_placeholder_and_the_worked_examples(db: Session) -> None:
    data = bind_model.parse(LIKELIHOOD_MODEL.read_bytes())
    assert data["fitted_on"]["synthetic"] is True
    model = BindModel(coefficients=data, fitted_on=data["fitted_on"])
    version = ConfigVersion(id=uuid.uuid4(), number=1)
    R = bind_model.Read
    reads = {
        "broker_hit_ratio_vs_book": R(5.0),
        "office_hit_ratio_vs_book": R(2.0),
        "days_to_effective_date": R(42),
        "is_renewal": R("yes"),
        "line_count": R(2),
        "broker_kind": R("retailer"),
    }
    out = bind_model.score(version, model, reads, Decimal("0.41"), hr.factor)
    assert out["evaluated"] and out["eta"] == "0.4950" and out["probability"] == "0.6213"
    assert out["factor"] == "75.00" and out["capped"] is True
    out = bind_model.score(
        version, model, {**reads, "is_renewal": R("no")}, Decimal("0.41"), hr.factor
    )
    assert out["probability"] == "0.4738" and out["factor"] == "62.76" and not out["capped"]
    low = {
        **reads,
        "broker_hit_ratio_vs_book": R(-30.0),
        "office_hit_ratio_vs_book": R(-20.0),
        "days_to_effective_date": R(10),
        "is_renewal": R("no"),
        "line_count": R(1),
        "broker_kind": R("wholesaler"),
    }
    out = bind_model.score(version, model, low, Decimal("0.41"), hr.factor)
    assert out["eta"] == "-1.7100" and out["probability"] == "0.1532" and out["factor"] == "25.00"
    # A very large or very small log-odds is worked out without overflowing.
    huge = {**reads, "days_to_effective_date": R(10)}
    data_far = {**data, "intercept": -900.0}
    far = bind_model.score(
        version, BindModel(coefficients=data_far, fitted_on=data["fitted_on"]), huge,
        Decimal("0.41"), hr.factor,
    )  # fmt: skip
    assert far["probability"] == "0.0000" and far["factor"] == "25.00"
    # A missing input: the model is not evaluated, and says what was missing.
    out = bind_model.score(
        version, model, {**reads, "office_hit_ratio_vs_book": R(None, "no office")},
        Decimal("0.41"), hr.factor,
    )  # fmt: skip
    assert not out["evaluated"] and out["missing"][0]["why"] == "no office"


@pytest.mark.parametrize(
    "change, fault",
    [
        (lambda d: d["inputs"].append({**d["inputs"][0], "name": "premium_size"}), "never rates"),
        (lambda d: d.update(extra=1), "unknown keys"),
        (lambda d: d["inputs"][2]["bands"][1].update({"from": 16}), "gap"),
        (lambda d: d.pop("fitted_on"), "fitted_on"),
        (lambda d: d.pop("hit_ratio"), "hit_ratio"),
        (lambda d: d["inputs"][3]["levels"].update({"maybe": 1}), "not one of"),
        (lambda d: d["hit_ratio"].update({"k": 0}), "more than 0"),
        (lambda d: d["inputs"][3].update({"reference": ["no"]}), "reference must be a level"),
    ],
)
def test_a_model_file_is_refused_with_its_faults(change: Any, fault: str) -> None:
    data = json.loads(LIKELIHOOD_MODEL.read_text())
    change(data)
    with pytest.raises(bind_model.ModelRefused) as refused:
        bind_model.parse(json.dumps(data).encode())
    assert any(fault in f for f in refused.value.faults), refused.value.faults


def test_a_model_gives_the_likelihood_to_bind_only_once_approved(
    db: Session, person: Person
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    submission = db.scalars(
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .where(
            Submission.stage == Stage.TRIAGED,
            Score.state == ScoreState.SCORED,
            # Every input the placeholder reads is there: an office, an effective date.
            Submission.office_id.is_not(None),
            Submission.effective_date.is_not(None),
        )
        .order_by(Submission.reference)
    ).first()
    assert submission is not None
    run.rescore(db, submission)
    before = current_score(db, submission)
    assert before is not None and before.bind_model_version_id is None
    level = before.factors["likelihood_to_bind"]["level"]
    assert before.factors["likelihood_to_bind"]["model"] is None, (
        "with no model, section 9b's record"
    )
    # A draft changes nothing.
    version = bind_model.load(db, owner, LIKELIHOOD_MODEL.read_bytes(), "model.json")
    with pytest.raises(bind_model.ModelRefused):
        bind_model.load(db, owner, LIKELIHOOD_MODEL.read_bytes(), "again.json")
    run.rescore(db, submission)
    draft_score = current_score(db, submission)
    assert draft_score is not None and draft_score.bind_model_version_id is None
    assert draft_score.factors["likelihood_to_bind"]["level"] == level
    # Approved by someone else, it gives the likelihood to bind and names the version; the score,
    # which ticks only the flag score, does not move.
    submitted_round = approval.submit(db, owner, version)
    with pytest.raises(approval.ApprovalRefused, match="someone else"):
        approval.approve(db, owner, version, expected_round=submitted_round.round)
    approval.approve(
        db, person(RoleKey.CONFIGURATION_APPROVER), version, expected_round=submitted_round.round
    )
    run.rescore(db, submission)
    after = current_score(db, submission)
    assert after is not None
    model = after.factors["likelihood_to_bind"]["model"]
    assert model["evaluated"], model.get("missing")
    assert after.bind_model_version_id == version.id
    assert Decimal(25) <= Decimal(model["factor"]) <= Decimal(75)
    assert after.factors["likelihood_to_bind"]["level"] == hr.level(Decimal(model["factor"]))
    assert after.value == draft_score.value
    expected = [i["name"] for i in bind_model.parse(LIKELIHOOD_MODEL.read_bytes())["inputs"]]
    assert [i["name"] for i in model["inputs"]] == expected
    assert "synthetic" in after.factors["likelihood_to_bind"]["words"]


# -- replays ----------------------------------------------------------------------------------


def test_the_seed_ran_one_replay(db: Session) -> None:
    runs = db.scalars(select(ReplayRun)).all()
    assert len(runs) == 1 and runs[0].status == ReplayStatus.DONE
    assert runs[0].scope == ReplayScope.CLOSED_HISTORY
    results = db.scalar(select(func.count()).where(ReplayResult.run_id == runs[0].id))
    assert results == runs[0].counts["submissions"] > 0


def test_a_replay_writes_no_score_and_its_figures_add_up(db: Session, person: Person) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = bind_model.load(db, owner, LIKELIHOOD_MODEL.read_bytes(), "model.json")
    scores = db.scalar(select(func.count()).select_from(Score))
    evaluations = db.scalar(select(func.count()).select_from(RuleEvaluation))
    current = {s.submission_id: s.id for s in db.scalars(select(Score).where(Score.is_current))}
    started = replay.start(
        db, owner, owner.organisation_id, {"bind_model": str(version.id)}, ReplayScope.OPEN_BOOK
    )
    done = replay.execute(db, started)
    assert db.scalar(select(func.count()).select_from(Score)) == scores
    assert db.scalar(select(func.count()).select_from(RuleEvaluation)) == evaluations
    assert {
        s.submission_id: s.id for s in db.scalars(select(Score).where(Score.is_current))
    } == current
    counts = done.counts
    assert sum(counts["tiers"]["current"].values()) == counts["submissions"]
    assert sum(counts["tiers"]["replayed"].values()) == counts["submissions"]
    rows = db.scalars(select(ReplayResult).where(ReplayResult.run_id == done.id)).all()
    assert len(rows) == counts["submissions"]
    assert counts["moved_up"] == sum(r.factors["rank"] < r.factors["current"]["rank"] for r in rows)
    assert counts["tier_changed"] == sum(str(r.tier) != r.factors["current"]["tier"] for r in rows)


def test_replays_through_the_api(
    client: TestClient, sign_in: SignIn, db: Session, person: Person
) -> None:
    from app.main import app

    class Inline:
        def replay(self, run_id: uuid.UUID) -> None:
            found = db.get(ReplayRun, run_id)
            assert found is not None
            replay.execute(db, found)

    app.dependency_overrides[replay.get_scheduler] = lambda: Inline()
    try:
        owner = sign_in("margarethe")
        listed = client.get("/api/triage/replays", headers=owner).json()
        assert listed["can_run"] and listed["runs"]
        appetite = next(v for v in listed["replayable"] if v["kind"] == "appetite_rules")
        made = client.post(
            "/api/triage/replays",
            headers=owner,
            json={"versions": {"appetite_rules": appetite["id"]}, "scope": "open_book"},
        )
        assert made.status_code == 201, made.text
        page = client.get(
            f"/api/triage/replays/{made.json()['id']}?sort=moved&order=desc", headers=owner
        ).json()
        assert (page["run"]["status"] == "done" and page["total"] == len(page["items"])) or page[
            "total"
        ] > 50
        # The same version as today: nothing moves.
        assert all(i["rank"] == i["current_rank"] for i in page["items"])
        # The manager reads replays but cannot run one.
        manager = sign_in("constance")
        assert client.get("/api/triage/replays", headers=manager).json()["can_run"] is False
        refused = client.post(
            "/api/triage/replays",
            headers=manager,
            json={"versions": {"appetite_rules": appetite["id"]}},
        )
        assert refused.status_code == 403
    finally:
        app.dependency_overrides.pop(replay.get_scheduler, None)


def test_loading_a_model_through_the_api(client: TestClient, sign_in: SignIn) -> None:
    owner = sign_in("margarethe")
    loaded = client.post(
        "/api/triage/likelihood-models",
        headers=owner,
        files={"file": ("model.json", LIKELIHOOD_MODEL.read_bytes(), "application/json")},
    )
    assert loaded.status_code == 201, loaded.text
    waiting = loaded.json()["waiting"]
    assert waiting["synthetic"] and waiting["version"]["status"] == "draft"
    assert next(i["name"] for i in waiting["inputs"]) == "broker_hit_ratio_vs_book"
    bad = client.post(
        "/api/triage/likelihood-models",
        headers=owner,
        files={"file": ("x.json", b"{}", "application/json")},
    )
    assert bad.status_code == 422


# -- the tick's jobs -----------------------------------------------------------------------------


def test_the_calibration_memo_equals_the_counts_behind_it(db: Session) -> None:
    from app.models import CalibrationMemo, Organisation
    from app.triage import memo

    organisation = db.scalars(select(Organisation)).one()
    scores = db.scalar(select(func.count()).select_from(Score))
    done = memo.weekly(db, organisation, date(2026, 11, 16))
    assert done == {"memo": 1, "replays": 2}
    assert memo.weekly(db, organisation, date(2026, 11, 18)) == {"memo": 0, "replays": 0}
    assert db.scalar(select(func.count()).select_from(Score)) == scores, "changes no score"
    written = db.scalars(select(CalibrationMemo)).one()
    closed_id = written.sections[-1]["closed_history_replay_id"]
    rows = db.scalars(select(ReplayResult).where(ReplayResult.run_id == uuid.UUID(closed_id))).all()
    quoted = [r for r in rows if r.factors["outcome"] in ("bound", "quoted, not bound")]
    book, tiers, levels = written.sections[0], written.sections[1], written.sections[2]
    assert book["rows"][0]["quoted"] == len(quoted)
    assert book["rows"][0]["bound"] == sum(r.factors["outcome"] == "bound" for r in quoted)
    for section in (tiers, levels):
        assert sum(r["quoted"] for r in section["rows"]) == len(quoted)
        for row in section["rows"]:
            assert len(row["submissions"]) == row["quoted"]
            behind = [r for r in quoted if str(r.submission_id) in row["submissions"]]
            assert row["bound"] == sum(r.factors["outcome"] == "bound" for r in behind)


@pytest.mark.parametrize("day", [date(2026, 11, d) for d in (20, 21, 22)])
def test_a_stale_score_is_worked_out_again_under_its_versions(db: Session, day: date) -> None:
    from app.models import Brief, DecisionBasis, Organisation
    from app.tick.brief import write_briefs
    from app.triage import memo

    organisation = db.scalars(select(Organisation)).one()
    assert memo.refresh_stale(db, organisation, date(2026, 11, 16)) == {"refreshed": 0}
    submission = _with_documents(db)
    basis = db.scalars(
        select(DecisionBasis).where(
            DecisionBasis.submission_id == submission.id,
            DecisionBasis.current.is_(True),
            DecisionBasis.decision == "triage",
        )
    ).first()
    assert basis is not None
    basis.facts = [{**basis.facts[0], "value": "a value no longer held"}, *basis.facts[1:]]
    db.flush()
    before = current_score(db, submission)
    write_briefs(db, organisation, day)
    assert memo.refresh_stale(db, organisation, day) == {"refreshed": 1}
    after = current_score(db, submission)
    assert after is not None and before is not None and after.id != before.id
    assert after.settings_version_id == before.settings_version_id
    assert after.playbook_version_id == before.playbook_version_id
    assert after.bind_model_version_id == before.bind_model_version_id
    assert (
        db.get_one(RuleEvaluation, after.evaluation_id).version_id
        == db.get_one(RuleEvaluation, before.evaluation_id).version_id
    )
    assert memo.refresh_stale(db, organisation, day) == {"refreshed": 0}
    written = db.scalars(select(Brief).where(Brief.for_date == day)).all()
    assert written
    for brief in written:
        changes = [i for i in brief.items if i["kind"] == "scores_refreshed"]
        roles = db.get_one(User, brief.user_id).role_keys
        assert len(changes) == int(RoleKey.CONFIGURATION_OWNER in roles)


# -- the triage design assistant ------------------------------------------------------------


class AssistantStandIn:
    """Answers the assistant's task the same way every time, like the answer-key stand-in:
    a Considered on a short time to the effective date, and the hit ratio ticked."""

    model = "answer-key-stand-in"

    def __init__(self, settings: dict[str, Any] | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.settings = settings

    def structured(self, **kwargs: Any) -> Any:
        from app import llm

        assert kwargs["task"] == "triage.assistant"
        self.calls.append(kwargs)
        rule = {
            "passage": "",
            "name": "Short notice",
            "rule_set": "Triage design",
            "applies_to": "submission",
            "line": "",
            "conditions": [
                {"field": "days_to_effective_date", "is": "less_than", "value": "15", "values": []}
            ],
            "outcome": "consider",
            "message": "Less than 15 days to the effective date",
            "replaces": "",
        }
        unchanged = ("points_prefer", "points_flag", "hit_ratio_k", "hit_ratio_min_quotes")
        settings = self.settings or {
            **dict.fromkeys(unchanged),
            "components": [
                {"key": "flags", "on": True, "weight": 60},
                {"key": "hit_ratio", "on": True, "weight": 40},
            ],
            "tier_values": None,
        }
        return llm.Reply(
            data={
                "reply": "Consider short notice only, and weigh the broker's record in.",
                "rules": [rule],
                "notes": [],
                "settings": settings,
            },
            model=self.model,
        )


class Later:
    """As in the app, the reply comes after the answer to the request: the test asks for it."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.asked: list[tuple[uuid.UUID, uuid.UUID]] = []

    def reply(self, version_id: uuid.UUID, message_id: uuid.UUID) -> None:
        self.asked.append((version_id, message_id))

    def now(self) -> ConfigMessage | None:
        from app.triage import assistant

        version_id, message_id = self.asked[-1]
        return assistant.reply(self.db, self.db.get_one(ConfigVersion, version_id), message_id)


TEXTS = dict(odd("What if the broker's record counted?"))


@pytest.mark.parametrize("text", TEXTS.values(), ids=TEXTS)
def test_the_assistant_replies_to_a_text_of_any_shape(
    text: str, client: TestClient, sign_in: SignIn, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import llm
    from app.main import app
    from app.triage import assistant

    later, stand_in = Later(db), AssistantStandIn()
    monkeypatch.setitem(app.dependency_overrides, assistant.get_scheduler, lambda: later)
    monkeypatch.setattr(llm, "get_client", lambda: stand_in)
    # It is given the versions and never the text. The test after this one runs it.
    monkeypatch.setattr(replay, "execute", lambda *_: None)
    owner = sign_in("margarethe")
    assert client.post("/api/triage/assistant", headers=owner).status_code == 201
    said = client.post(
        "/api/triage/assistant/messages",
        headers=owner,
        data={"text": text},
        files=[("files", ("notes.txt", b"Short notice business binds less.", "text/plain"))],
    )
    if not text.strip() or len(text) > 8000:
        assert said.status_code == 422 and not later.asked
        return
    assert said.status_code == 201, said.text
    reply = later.now()
    assert reply is not None and reply.proposed is not None and reply.proposed["replay_id"]
    written, sent = stand_in.calls[-1]["parts"]
    assert written.text.endswith(f"The person now writes: {text}")
    assert "Short notice business" in sent.text
    kept = db.get_one(ConfigMessage, later.asked[-1][1])
    assert kept.body == text and reply.author == "model"


def test_the_assistants_draft_goes_through_the_usual_decision_and_approval(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    person: Person,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import llm
    from app.main import app
    from app.triage import assistant

    stand_in = AssistantStandIn()
    monkeypatch.setattr(llm, "get_client", lambda: stand_in)

    later = Later(db)
    app.dependency_overrides[assistant.get_scheduler] = lambda: later
    try:
        owner = sign_in("margarethe")
        assert client.get("/api/triage/assistant", headers=owner).json()["can_start"]
        started = client.post("/api/triage/assistant", headers=owner)
        assert started.status_code == 201, started.text
        version_id = started.json()["version"]["id"]
        scores = {s.id for s in db.scalars(select(Score).where(Score.is_current))}
        message = partial(
            client.build_request,
            "POST",
            "/api/triage/assistant/messages",
            headers=owner,
            data={"text": "What if the broker's record counted?"},
            files=[("files", ("notes.txt", b"Short notice business binds less.", "text/plain"))],
        )
        said = client.send(message())
        assert said.status_code == 201, said.text
        later.now()
        # The same message again after the reply, as a retry sends it, then taken back.
        replies: list[tuple[int, ConfigMessage | None]] = []

        def once_more() -> Response:
            # Not through the closer look's own sending again, which would take over the watch.
            answer = original(client, message())
            replies.append((answer.status_code, later.now()))
            return answer

        # Watched as the closer look watches a request sent twice (rows made anew, times moved);
        # the first of the two is the one above.
        sends = iter([lambda: said, once_more])
        with taken_back(db):
            twice(lambda: next(sends)(), "POST /api/triage/assistant/messages")
            assert [(status, reply and reply.author) for status, reply in replies] == [
                (201, "model")
            ]
            assert "Short notice business" in stand_in.calls[-1]["parts"][1].text
        thread = client.get("/api/triage/assistant", headers=owner).json()
        reply = thread["messages"][-1]
        assert reply["author"] == "model"
        assert [r["decision"] for r in reply["rules"]] == ["undecided"]
        assert reply["settings"] == {
            "component flags": "ticked, weight 60",
            "component hit_ratio": "ticked, weight 40",
        }
        assert reply["replay"]["scope"] == "closed_history" and reply["replay"]["status"] == "done"
        assert thread["messages"][0]["files"] == ["notes.txt"]
        assert "Short notice business" in stand_in.calls[0]["parts"][1].text
        # Nothing applies yet: no score changed, the draft and the settings wait.
        assert {s.id for s in db.scalars(select(Score).where(Score.is_current))} == scores
        version = db.get(ConfigVersion, uuid.UUID(version_id))
        assert version is not None and version.status == "draft"
        # It cannot be submitted with anything undecided.
        refused = client.post(f"/api/config/versions/{version_id}/submit", headers=owner, json={})
        assert refused.status_code == 409 and "undecided" in refused.json()["detail"]
        # Decided, submitted, and approved by someone else, as any other version.
        rule_id = reply["rules"][0]["id"]
        decided = client.post(
            f"/api/config/rules/{rule_id}/decision", headers=owner, json={"decision": "confirmed"}
        )
        assert decided.status_code == 200, decided.text
        submitted = client.post(f"/api/config/versions/{version_id}/submit", headers=owner, json={})
        assert submitted.status_code == 200, submitted.text
        approved = client.post(
            f"/api/config/versions/{version_id}/approve",
            headers=sign_in("silas"),
            json={"round": submitted.json()["approvals"][-1]["round"]},
        )
        assert approved.status_code == 200, approved.text
        # The manager reads the conversation but cannot write to it.
        manager = sign_in("constance")
        assert client.get("/api/triage/assistant", headers=manager).status_code == 200
        assert client.post("/api/triage/assistant", headers=manager).status_code == 403
    finally:
        app.dependency_overrides.pop(assistant.get_scheduler, None)


def test_the_assistant_proposes_no_new_component(db: Session, person: Person) -> None:
    from app.triage import assistant
    from app.triage.settings import NUMBERS

    properties = assistant.SCHEMA["properties"]["settings"]["properties"]
    assert set(properties) == {*NUMBERS, "components", "tier_values"}
    assert assistant.SCHEMA["properties"]["settings"]["additionalProperties"] is False
    keys = properties["components"]["items"]["properties"]["key"]["enum"]
    assert keys == ["flags", "hit_ratio", "likelihood_to_bind", "profitability"]
    # A key outside the settings is ignored, never stored.
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = assistant.start(db, owner)
    kept = assistant._settings(db, owner, version, {"weight_size_of_premium": 40})
    assert kept == {}
    # A component that is not available yet is refused by the settings' own check.
    refused = assistant._settings(
        db,
        owner,
        version,
        {"components": [{"key": "likelihood_to_bind", "on": True, "weight": 10}]},
    )
    assert "likelihood to bind is not available yet" in refused["settings_problem"]


def test_the_assistants_components_and_tier_values_are_lists_both_model_routes_take(
    db: Session, person: Person
) -> None:
    from app import llm
    from app.triage import assistant
    from app.triage import settings as score_settings

    # A map with open keys fits neither GPT's strict mode nor Anthropic's rules.
    assert llm.schema_misfits(assistant.SCHEMA, "foundry-gpt") == []
    assert llm.schema_misfits(assistant.SCHEMA, "anthropic") == []
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = assistant.start(db, owner)

    def propose(**values: Any) -> dict[str, Any]:
        return assistant._settings(db, owner, version, values)

    # An entry given twice is refused with its reason, never merged.
    twice = propose(
        tier_values=[{"tier": "preferred", "value": 4}, {"tier": "preferred", "value": 5}]
    )
    assert twice == {"settings_problem": "preferred given more than once in the tier values"}
    again = propose(components=[{"key": "flags", "on": True, "weight": 50}] * 2)
    assert again == {"settings_problem": "flags given more than once in the components"}
    unknown = propose(components=[{"key": "size", "on": True, "weight": 5}])
    assert unknown == {"settings_problem": "size: not a component the score settings hold"}
    assert score_settings.draft_version(db, owner.organisation_id) is None

    # Kept as the settings hold them, the rest as they were.
    kept = propose(tier_values=[{"tier": "preferred", "value": 5}])
    assert "settings_problem" not in kept, kept
    draft = score_settings.draft_version(db, owner.organisation_id)
    assert draft is not None
    held = score_settings.settings_of(db, draft)
    assert held is not None and held.tier_values == {
        "preferred": Decimal(5),
        "considered": Decimal(2),
        "undesirable": Decimal(1),
    }


def test_a_score_with_no_playbook_reads_the_approved_one_when_a_flag_arrives(
    db: Session, person: Person
) -> None:
    from app.rules.loader import current_version

    submission = _with_documents(db)
    score = current_score(db, submission)
    assert score is not None
    if score.playbook_version_id is not None:  # the seed read it already: start without
        score.playbook_version_id = None
        db.flush()
    playbook = current_version(db, submission.organisation_id, ConfigKind.PLAYBOOK)
    if playbook is None:
        playbook = _approved_playbook(db, person)
    run.rerun_kept(db, submission)
    after = current_score(db, submission)
    assert after is not None and after.playbook_version_id == playbook.id


def test_the_book_read_once_gives_the_same_counts_as_the_database(db: Session) -> None:
    from app.models import Organisation
    from app.rules.industry import current_appetite_version

    organisation = db.scalars(select(Organisation)).one()
    version = current_appetite_version(db, organisation.id)
    assert version is not None
    days = [date(2025, 3, 1), date(2026, 1, 15), date(2026, 11, 16)]
    asked = {
        (day, by): hr.counts_by(db, organisation.id, day, by, version.id)
        for day in days
        for by in ("broker", "office", "industry_type")
    }
    brokers = {day: hr.counts_by_broker(db, organisation.id, day) for day in days}
    with hr.reading(db, organisation.id):
        for (day, by), counts in asked.items():
            assert hr.counts_by(db, organisation.id, day, by, version.id) == counts, (day, by)
        for day, counts in brokers.items():
            assert hr.counts_by_broker(db, organisation.id, day) == counts


def test_the_tick_writes_the_weekly_memo_once(db: Session) -> None:
    """In the tick the work runs on its own session; a caller holding its own transaction
    (as here) gets it done inside that transaction."""
    from app.models import Organisation
    from app.triage import memo

    organisation = db.scalars(select(Organisation)).one()
    assert memo.weekly_job(db, organisation, date(2026, 11, 23)) == {"memo": 1, "replays": 2}
    assert memo.weekly_job(db, organisation, date(2026, 11, 25)) == {"memo": 0, "replays": 0}
