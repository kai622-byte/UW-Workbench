"""The playbook: its versions, uploaded, drafted, decided, submitted and
approved like the appetite guide; and the flags a model spots in a submission's documents,
checked against their page and decided by a person.

The model is the answer-key stand-in (`uw_evals.playbook.PlaybookAnswerKey`): it drafts
from the playbook's answer key and spots the planted claim by its words.
"""

from __future__ import annotations

import io
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from app import approval, llm
from app.enums import (
    ConfigKind,
    Decision,
    Evidence,
    GuideNoteKind,
    RoleKey,
    SpottedFlagStatus,
    Stage,
    VersionStatus,
)
from app.guide import chat, playbook, spotting, upload, walkthrough
from app.main import app
from app.models import (
    ActivityEvent,
    ConfigVersion,
    Event,
    GuideNote,
    GuidePassage,
    Loss,
    Organisation,
    SpottedFlag,
    Submission,
    User,
)
from app.rules import versions
from app.rules.check import RuleRefused, RuleSpec, check_rule
from app.rules.loader import LoadRefused, parse
from app.rules.vocabulary import vocabulary
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_evals.playbook import PlaybookAnswerKey, Tamper
from uw_synth.inputs import PLAYBOOK, PLAYBOOK_FLAGS

SignIn = Callable[[str], dict[str, str]]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PLANTED_PASSAGE = "Synthetic Playbook!D21"


class InlineDrafting:
    """Drafts at once on the test's own session, instead of after the response."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def draft(self, version_id: uuid.UUID) -> None:
        version = self._db.get_one(ConfigVersion, version_id)
        upload.draft(self._db, version)
        self._db.flush()
        if upload.state(self._db, version).state == "drafted":
            chat.ask(self._db, version)
            self._db.flush()


@pytest.fixture
def stand_in(monkeypatch: pytest.MonkeyPatch) -> Callable[..., PlaybookAnswerKey]:
    def install(tamper: Tamper | None = None) -> PlaybookAnswerKey:
        model = PlaybookAnswerKey(tamper)
        monkeypatch.setattr(llm, "get_client", lambda: model)
        return model

    return install


@pytest.fixture
def drafting(client: TestClient, db: Session) -> Iterator[None]:
    app.dependency_overrides[upload.get_scheduler] = lambda: InlineDrafting(db)
    yield


def _current(db: Session, person: Callable[[RoleKey], User]) -> ConfigVersion:
    found = playbook.current(db, person(RoleKey.CONFIGURATION_OWNER).organisation_id)
    assert found is not None
    return found


def _upload(client: TestClient, sign_in: SignIn) -> dict[str, Any]:
    response = client.post(
        "/api/guide/upload?kind=playbook",
        headers=sign_in("margarethe"),
        files={"file": (PLAYBOOK.name, PLAYBOOK.read_bytes(), XLSX)},
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def _guide(client: TestClient, sign_in: SignIn, version_id: str) -> dict[str, Any]:
    response = client.get(f"/api/guide/versions/{version_id}", headers=sign_in("margarethe"))
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def _items(guide: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return [x for step in guide["steps"] for p in step["passages"] for x in p[key]] + [
        x for step in guide["steps"] for x in step[key]
    ]


# -- the seeded playbook ---------------------------------------------------------------------


def test_the_seed_approves_the_expected_playbook(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    version = _current(db, person)
    notes = db.scalars(select(GuideNote).where(GuideNote.version_id == version.id)).all()
    assert sum(1 for n in notes if n.kind == GuideNoteKind.LOOK_FOR) == 59
    assert sum(1 for n in notes if n.kind == GuideNoteKind.NOTE) == 15
    assert all(n.decision == Decision.CONFIRMED for n in notes)
    planted = next(
        x
        for x in playbook.look_fors(db, version)
        if x.passage and x.passage.locator == PLANTED_PASSAGE
    )
    assert planted.scope.industry_key == "habitational"
    assert planted.scope.line is not None and planted.scope.line.value == "general_liability"


# -- a version of the playbook ---------------------------------------------------------------


def test_an_uploaded_playbook_is_drafted_as_rules_look_fors_and_notes(
    client: TestClient,
    sign_in: SignIn,
    drafting: None,
    stand_in: Callable[..., PlaybookAnswerKey],
) -> None:
    model = stand_in()
    uploaded = _upload(client, sign_in)
    assert uploaded["kind"] == "playbook"
    assert model.calls == ["playbook.draft", "guide.ask"]
    guide = _guide(client, sign_in, uploaded["version_id"])
    assert guide["kind"] == "playbook"
    assert guide["drafting"]["state"] == "drafted"
    assert guide["counts"]["rules"] == 35
    assert guide["counts"]["look_fors"] == 59
    assert guide["counts"]["notes"] == 15
    # The same as the approved version: carried, confirmed already.
    assert guide["counts"]["carried"] == 35
    assert all(r["outcome"] in ("flag", "comment") for r in _items(guide, "rules"))
    listed = client.get("/api/guide?kind=playbook", headers=sign_in("margarethe")).json()
    assert listed[0]["version_id"] == uploaded["version_id"]
    appetite = client.get("/api/guide", headers=sign_in("margarethe")).json()
    assert uploaded["version_id"] not in {v["version_id"] for v in appetite}


def test_a_playbook_rule_is_only_a_red_or_green_flag_or_a_comment(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    vocab = vocabulary(db, person(RoleKey.CONFIGURATION_OWNER).organisation_id)
    for outcome in ("flag", "prefer", "comment"):
        spec = RuleSpec(
            name="x",
            rule_set="Playbook",
            applies_to="line",
            line="general_liability",
            conditions=[("claims_5y_count", "greater_than", 2)],
            outcome=outcome,
            message="x",
        )
        assert check_rule(vocab, ConfigKind.PLAYBOOK, spec).outcome == outcome
    for outcome in ("decline", "consider", "na", "recommend"):
        spec = RuleSpec(
            name="x",
            rule_set="Playbook",
            applies_to="line",
            line="general_liability",
            conditions=[("claims_5y_count", "greater_than", 2)],
            outcome=outcome,
            message="x",
        )
        with pytest.raises(RuleRefused):
            check_rule(vocab, ConfigKind.PLAYBOOK, spec)
    # The loader refuses such a row as well.
    workbook = load_workbook(PLAYBOOK_FLAGS)
    sheet = workbook["Rules"]
    header = [c.value for c in sheet[1]]
    sheet.cell(2, header.index("Outcome") + 1).value = "decline"
    out = io.BytesIO()
    workbook.save(out)
    with pytest.raises(LoadRefused):
        parse(
            db,
            person(RoleKey.CONFIGURATION_OWNER).organisation_id,
            ConfigKind.PLAYBOOK,
            out.getvalue(),
        )


def test_a_drafted_decline_is_kept_as_a_note_not_a_rule(
    client: TestClient,
    sign_in: SignIn,
    drafting: None,
    stand_in: Callable[..., PlaybookAnswerKey],
) -> None:
    def tamper(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "playbook.draft":
            data["rules"][0]["outcome"] = "decline"
        return data

    stand_in(tamper)
    guide = _guide(client, sign_in, _upload(client, sign_in)["version_id"])
    assert guide["counts"]["rules"] == 34
    refused = [n for n in _items(guide, "notes") if "not kept" in n["text"]]
    assert len(refused) == 1


def test_an_undecided_passage_blocks_submitting_and_the_submitter_cannot_approve(
    client: TestClient,
    db: Session,
    sign_in: SignIn,
    drafting: None,
    stand_in: Callable[..., PlaybookAnswerKey],
) -> None:
    def tamper(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "playbook.draft":
            data["look_fors"][0]["text"] = "Something new to look for."
        return data

    stand_in(tamper)
    version_id = _upload(client, sign_in)["version_id"]
    owner = sign_in("margarethe")
    refused = client.post(f"/api/config/versions/{version_id}/submit", headers=owner, json={})
    assert refused.status_code == 409
    assert "notes are undecided" in refused.json()["detail"]
    guide = _guide(client, sign_in, version_id)
    fresh = [n for n in _items(guide, "notes") if n["decision"] == "undecided"]
    assert [n["kind"] for n in fresh] == ["look_for"]
    decided = client.post(
        f"/api/config/notes/{fresh[0]['id']}/decision",
        headers=owner,
        json={"decision": "confirmed"},
    )
    assert decided.status_code == 200, decided.text
    submitted = client.post(f"/api/config/versions/{version_id}/submit", headers=owner, json={})
    assert submitted.status_code == 200, submitted.text
    # The CUO holds no approval permission; with it, the database still refuses the submitter.
    version = db.get_one(ConfigVersion, uuid.UUID(version_id))
    submitter = db.get_one(User, version.created_by_user_id)
    shown = submitted.json()["approvals"][-1]["round"]
    with pytest.raises(approval.ApprovalRefused, match="someone else"):
        approval.approve(db, submitter, version, expected_round=shown)
    approved = client.post(
        f"/api/config/versions/{version_id}/approve",
        headers=sign_in("silas"),
        json={"round": submitted.json()["approvals"][-1]["round"]},
    )
    assert approved.status_code == 200, approved.text
    db.refresh(version)
    assert version.status == VersionStatus.APPROVED
    kinds = {e.kind for e in db.scalars(select(Event).where(Event.subject_id == version.id))}
    assert {"version_submitted", "version_approved"} <= {str(k) for k in kinds}


def test_a_playbook_of_look_fors_alone_can_be_submitted(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = ConfigVersion(
        organisation_id=owner.organisation_id,
        kind=ConfigKind.PLAYBOOK,
        number=99,
        status=VersionStatus.DRAFT,
        origin="manual",
        created_by_user_id=owner.id,
    )
    db.add(version)
    db.flush()
    db.add(
        GuideNote(
            organisation_id=owner.organisation_id,
            version_id=version.id,
            text="A fire on the premises.",
            kind=GuideNoteKind.LOOK_FOR,
            origin="manual",
            decision=Decision.CONFIRMED,
        )
    )
    db.flush()
    assert versions.blockers(db, version) == []


# -- spotting -------------------------------------------------------------------------------


@pytest.fixture
def planted(db: Session) -> Submission:
    """The seeded submission whose loss run tells of an assault (generator 0.6.0)."""
    found = db.scalars(
        select(Submission)
        .join(Loss, Loss.submission_id == Submission.id)
        .where(Loss.description.ilike("%assault%"))
    ).first()
    assert found is not None and found.stage in spotting.READ_STAGES
    return found


def _flags(db: Session, submission: Submission) -> list[SpottedFlag]:
    return list(db.scalars(select(SpottedFlag).where(SpottedFlag.submission_id == submission.id)))


def test_a_flag_whose_words_are_on_the_page_is_recorded_with_its_page(
    db: Session, planted: Submission, stand_in: Callable[..., PlaybookAnswerKey]
) -> None:
    model = stand_in()
    reading = spotting.read(db, planted)
    assert reading is not None and model.calls == ["playbook.spot"]
    assert reading.kept == 1 and reading.not_found == 0
    (flag,) = _flags(db, planted)
    assert flag.status == SpottedFlagStatus.RECORDED
    assert flag.evidence == Evidence.VERIFIED
    assert flag.page == 1 and "assaulted" in flag.quote
    assert flag.document_id is not None and flag.prompt_version == "playbook-spot-2"
    assert flag.colour == "red"
    kinds = {
        str(e.kind) for e in db.scalars(select(Event).where(Event.submission_id == planted.id))
    }
    assert "flag_spotted" in kinds
    # Read again with nothing new: nothing is added twice, and the reading is not needed.
    assert spotting.version_to_read_again(db, planted) is None
    again = spotting.read(db, planted)
    assert again is not None and again.already == 1
    assert len(_flags(db, planted)) == 1


def test_a_quote_not_on_its_page_is_kept_as_source_not_found(
    db: Session, planted: Submission, stand_in: Callable[..., PlaybookAnswerKey]
) -> None:
    def tamper(task: str, data: dict[str, Any]) -> dict[str, Any]:
        for item in data["found"]:
            item["quote"] = "Armed robbery at the front desk"
        return data

    stand_in(tamper)
    reading = spotting.read(db, planted)
    assert reading is not None and reading.kept == 0 and reading.not_found == 1
    (flag,) = _flags(db, planted)
    assert flag.evidence == Evidence.NOT_FOUND
    from app.guide import flags

    assert flags.counts(flag) is False


def test_a_tampered_answer_with_points_or_advice_is_not_read(
    db: Session, planted: Submission, stand_in: Callable[..., PlaybookAnswerKey]
) -> None:
    def tamper(task: str, data: dict[str, Any]) -> dict[str, Any]:
        for item in data["found"]:
            item["points"] = -40
            item["tier"] = "Adverse"
            item["advice"] = "Decline this submission"
        data["recommendation"] = "decline"
        data["found"].append({"look_for": "L99", "source": "D1", "page": 1, "quote": "x",
                              "statement": "invented"})  # fmt: skip
        return data

    stand_in(tamper)
    reading = spotting.read(db, planted)
    assert reading is not None and reading.kept == 1
    assert any("L99" in i for i in reading.ignored)
    (flag,) = _flags(db, planted)
    assert "Decline" not in flag.statement
    assert planted.stage in spotting.READ_STAGES  # nothing moved


def test_a_short_quote_or_an_impossible_page_evidences_nothing(
    db: Session, planted: Submission, stand_in: Callable[..., PlaybookAnswerKey]
) -> None:
    def tamper(task: str, data: dict[str, Any]) -> dict[str, Any]:
        first = data["found"][0]
        data["found"] = [
            {**first, "quote": "e"},
            {**first, "page": 99_999_999_999, "quote": first["quote"] + " "},
        ]
        return data

    stand_in(tamper)
    reading = spotting.read(db, planted)
    assert reading is not None and reading.kept == 0 and reading.not_found == 2
    evidence = sorted(str(f.evidence) for f in _flags(db, planted))
    # A page out of range is no page, so neither quote can be checked against one.
    assert evidence == ["unevidenced", "unevidenced"]
    assert all(f.page in (None, 1) for f in _flags(db, planted))


def test_a_failed_reading_is_not_tried_again_on_the_same_documents(
    db: Session, planted: Submission, stand_in: Callable[..., PlaybookAnswerKey]
) -> None:
    def fail(task: str, data: dict[str, Any]) -> dict[str, Any]:
        raise llm.ModelError("the answer was cut off")

    stand_in(fail)
    assert spotting.read(db, planted) is None
    assert spotting.version_to_read_again(db, planted) is None


def test_only_the_look_fors_of_its_industry_and_lines_are_read(
    db: Session, planted: Submission
) -> None:
    version = playbook.current(db, planted.organisation_id)
    assert version is not None
    wanted = playbook.for_submission(db, planted, version)
    assert any(x.passage and x.passage.locator == PLANTED_PASSAGE for x in wanted)
    for x in wanted:
        assert x.scope.industry_key in (None, "habitational")
        assert x.scope.line is None or x.scope.line.value in planted.lines


# -- deciding a spotted flag -----------------------------------------------------------------


def _read(db: Session, planted: Submission) -> SpottedFlag:
    spotting.read(db, planted)
    db.commit()
    (flag,) = _flags(db, planted)
    return flag


def test_confirm_and_dismiss_need_fact_review_and_a_dismissal_needs_its_reason(
    client: TestClient,
    db: Session,
    sign_in: SignIn,
    planted: Submission,
    stand_in: Callable[..., PlaybookAnswerKey],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stand_in()
    flag = _read(db, planted)
    url = f"/api/submissions/{planted.id}/flags/{flag.id}"
    rescored: list[uuid.UUID] = []
    monkeypatch.setattr(spotting, "rescore", lambda db, s, user=None: rescored.append(s.id))
    assert client.post(url + "/confirm", headers=sign_in("margarethe")).status_code == 403
    listed = client.get(f"/api/submissions/{planted.id}/flags", headers=sign_in("priya")).json()
    assert listed["flags"][0]["counts"] is True and listed["flags"][0]["status"] == "recorded"
    assert listed["can_read_again"] is True
    no_reason = client.post(url + "/dismiss", headers=sign_in("priya"), json={"reason": " "})
    assert no_reason.status_code == 422
    dismissed = client.post(
        url + "/dismiss", headers=sign_in("priya"), json={"reason": "The gate was repaired"}
    )
    assert dismissed.status_code == 200, dismissed.text
    shown = dismissed.json()["flags"][0]
    assert shown["status"] == "dismissed" and shown["counts"] is False
    assert shown["reason"] == "The gate was repaired"
    confirmed = client.post(url + "/confirm", headers=sign_in("priya"))
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["flags"][0]["status"] == "confirmed"
    assert rescored == [planted.id, planted.id]
    decided = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == planted.id, ActivityEvent.action == "flag.decided"
        )
    ).all()
    assert len(decided) == 2


def test_both_decisions_score_again(
    db: Session, planted: Submission, stand_in: Callable[..., PlaybookAnswerKey],
    person: Callable[[RoleKey], User],
) -> None:  # fmt: skip
    stand_in()
    flag = _read(db, planted)
    before = db.scalar(
        select(ActivityEvent.id)
        .where(ActivityEvent.submission_id == planted.id, ActivityEvent.action == "triage.scored")
        .order_by(ActivityEvent.occurred_at.desc())
        .limit(1)
    )
    spotting.decide(db, person(RoleKey.UNDERWRITER), flag, confirm=True)
    after = db.scalar(
        select(ActivityEvent.id)
        .where(ActivityEvent.submission_id == planted.id, ActivityEvent.action == "triage.scored")
        .order_by(ActivityEvent.occurred_at.desc())
        .limit(1)
    )
    assert after is not None and after != before


def test_a_new_approved_version_does_not_rewrite_earlier_flags(
    db: Session,
    planted: Submission,
    stand_in: Callable[..., PlaybookAnswerKey],
    person: Callable[[RoleKey], User],
) -> None:
    stand_in()
    flag = _read(db, planted)
    spotting.decide(db, person(RoleKey.UNDERWRITER), flag, confirm=True)
    first = _current(db, person)
    owner, approver = person(RoleKey.CONFIGURATION_OWNER), person(RoleKey.CONFIGURATION_APPROVER)
    second = upload.upload(
        db, owner, PLAYBOOK.name, None, PLAYBOOK.read_bytes(), ConfigKind.PLAYBOOK
    )
    playbook.load_expected(db, owner, second, PLAYBOOK_FLAGS.read_bytes(), PLAYBOOK_FLAGS.name)
    versions.decide_all(db, owner, second, Decision.CONFIRMED)
    submitted_round = approval.submit(db, owner, second)
    approval.approve(db, approver, second, expected_round=submitted_round.round)
    db.flush()
    db.refresh(flag)
    # Nothing is read again by the new version alone.
    assert flag.version_id == first.id and flag.is_current
    assert flag.status == SpottedFlagStatus.CONFIRMED
    # A person asks: read under the new version, and the earlier flag stays with its own.
    spotting.read(db, planted, second, user=person(RoleKey.UNDERWRITER))
    db.flush()
    db.refresh(flag)
    assert flag.status == SpottedFlagStatus.CONFIRMED and flag.version_id == first.id
    assert flag.is_current is False
    newer = [f for f in _flags(db, planted) if f.version_id == second.id]
    assert len(newer) == 1 and newer[0].status == SpottedFlagStatus.RECORDED
    with pytest.raises(spotting.NotDecidable):
        spotting.decide(db, person(RoleKey.UNDERWRITER), flag, confirm=False, reason="x")


def test_rules_loaded_from_a_file_say_so_in_the_walk_through(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = upload.upload(
        db, owner, PLAYBOOK.name, None, PLAYBOOK.read_bytes(), ConfigKind.PLAYBOOK
    )
    playbook.load_expected(db, owner, version, PLAYBOOK_FLAGS.read_bytes(), PLAYBOOK_FLAGS.name)
    db.flush()
    out = walkthrough.build(db, version)
    rules = [r for s in out.steps for r in s.rules] + [
        r for s in out.steps for p in s.passages for r in p.rules
    ]
    # Not "added by hand": nobody wrote them on this screen.
    assert rules and {r.change for r in rules} == {"loaded"}
    assert out.counts.new == len(rules)


def test_reading_again_refuses_without_a_model(
    client: TestClient, sign_in: SignIn, planted: Submission
) -> None:
    response = client.post(f"/api/submissions/{planted.id}/flags/read", headers=sign_in("priya"))
    assert response.status_code == 503


def test_the_tick_reads_again_where_documents_changed(
    db: Session, planted: Submission, stand_in: Callable[..., PlaybookAnswerKey]
) -> None:
    model = stand_in()
    planted.stage = Stage.IN_REVIEW
    db.flush()
    organisation = db.get_one(Organisation, planted.organisation_id)
    first = spotting.read_changed(db, organisation, None)
    assert first["read"] >= 1 and first["flags"] >= 1
    calls = len(model.calls)
    second = spotting.read_changed(db, organisation, None)
    assert second["read"] == 0 and len(model.calls) == calls


def test_a_change_of_lines_reads_again_and_retires_what_no_longer_applies(
    db: Session, planted: Submission, stand_in: Callable[..., PlaybookAnswerKey]
) -> None:
    stand_in()
    flag = _read(db, planted)
    assert spotting.version_to_read_again(db, planted) is None
    # The general liability "look for" no longer applies once the line is not requested.
    planted.lines = ["property"]
    db.flush()
    version = spotting.version_to_read_again(db, planted)
    assert version is not None
    reading = spotting.read(db, planted, version)
    assert reading is not None and reading.retired == 1 and reading.changed
    db.refresh(flag)
    assert flag.is_current is False


def test_the_playbook_chat_can_propose_a_look_for(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = upload.upload(
        db, owner, PLAYBOOK.name, None, PLAYBOOK.read_bytes(), ConfigKind.PLAYBOOK
    )
    passage = db.scalars(
        select(GuidePassage).where(
            GuidePassage.version_id == version.id, GuidePassage.locator == PLANTED_PASSAGE
        )
    ).one()
    asked = chat.post(db, owner, version, "Only reading finds this one.", [passage.id])
    chat.store_reply(
        db,
        version,
        asked,
        {
            "reply": "Then it is a look for.",
            "fields": [],
            "rules": [],
            "notes": [],
            "look_fors": [{"passage": "", "text": "An assault on the premises."}],
        },
        "a model",
        {},
    )
    proposed = db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == version.id, GuideNote.kind == GuideNoteKind.LOOK_FOR
        )
    ).all()
    assert [(n.text, n.passage_id, n.decision) for n in proposed] == [
        ("An assault on the premises.", passage.id, Decision.UNDECIDED)
    ]


def test_a_large_submission_is_read_whole_in_several_requests(
    db: Session,
    planted: Submission,
    stand_in: Callable[..., PlaybookAnswerKey],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = stand_in()
    monkeypatch.setattr(spotting, "MAX_PAGE_CHARS", 200)
    monkeypatch.setattr(spotting, "MAX_CHARS", 400)
    reading = spotting.read(db, planted)
    assert model.calls.count("playbook.spot") > 1
    assert reading is not None and reading.kept == 1
    (flag,) = _flags(db, planted)
    assert flag.page == 1 and flag.evidence == Evidence.VERIFIED
