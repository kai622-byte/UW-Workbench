"""The summary a model writes: its checks, when it is written
and when it goes stale. No test calls a live model: constructed answers test the
checks, and recorded responses replay a real one."""

from __future__ import annotations

import os
import re
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app import decisions, llm
from app.config import get_settings
from app.decisions import FactChange
from app.enums import ActorType, RoleKey, Stage
from app.models import ActivityEvent, Fact, Score, Submission, SubmissionSummary, User
from app.risk import summary
from app.risk.prompts import PROMPT_VERSION
from app.workflow.moves import Move
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_synth import Dataset

SignIn = Callable[[str], dict[str, str]]


def _in_review(db: Session) -> Submission:
    return db.scalars(
        select(Submission).where(Submission.stage == Stage.IN_REVIEW).order_by(Submission.reference)
    ).first()  # type: ignore[return-value]


class Constructed:
    """A model that answers with what the test gives it."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.asked: list[str] = []

    @property
    def model(self) -> str:
        return "constructed"

    def structured(self, **request: Any) -> llm.Reply:
        self.asked.append(request["parts"][0].text)
        return llm.Reply(data=self.data, model="constructed")


def _source(sources: summary.Sources, kind: str, label_starts: str = "") -> summary.Source:
    return next(
        s for s in sources.items.values() if s.kind == kind and s.label.startswith(label_starts)
    )


def _answer(*opening: dict[str, Any], lines: list[dict[str, Any]] | None = None,
            missing: list[dict[str, Any]] | None = None) -> dict[str, Any]:  # fmt: skip
    return {"opening": list(opening), "lines": lines or [], "missing": missing or []}


def _with_claim(db: Session) -> tuple[Submission, summary.Sources, summary.Source]:
    for submission in db.scalars(
        select(Submission).where(Submission.stage == Stage.IN_REVIEW).order_by(Submission.reference)
    ):
        sources = summary.gather(db, submission)
        claims = [s for s in sources.items.values() if s.kind == "claim" and "paid $" in s.text]
        if claims:
            return submission, sources, claims[0]
    raise AssertionError("no seeded submission in review has a claim with an amount")


# -- the checks ------------------------------------------------------------------------------


def test_figures_are_read_as_written() -> None:
    found = [(f.value, f.tolerance) for f in summary.figures("Paid $12,500 on 3 claims in 2024.")]
    assert found == [(Decimal(n), Decimal(0)) for n in ("12500", "3", "2024")]
    scaled = summary.figures("about $1.2 million")[0]
    assert scaled == summary.Figure(Decimal("1200000"), Decimal(0))
    assert summary.figures("a loss of -$1,234")[0].value == Decimal(-1234)
    assert summary.figures("from 2022-2026")[1].value == Decimal(2026)  # a range, not a sign
    # An identifier and a name that holds a digit are not figures.
    assert summary.figures("[F12] Lakeview 7RD") == []


def test_a_sentence_is_kept_only_if_its_citations_resolve_and_its_figures_match(
    db: Session,
) -> None:
    submission, sources, claim = _with_claim(db)
    found = re.search(r"paid (\$[\d,]+)", claim.text)
    assert found is not None
    paid = found.group(1)  # "$12,500"
    lines = _source(sources, "fact", "Lines requested")
    data = _answer(
        {"text": f"One claim was paid {paid}.", "cites": [claim.id]},
        {"text": "It cites a source that does not exist.", "cites": ["F9999"]},
        {"text": f"The claim was paid {paid}0.", "cites": [claim.id]},
        {"text": "Nothing is cited here.", "cites": []},
        {"text": f"Paid {paid}, but the source cited is another.", "cites": [lines.id]},
    )
    checked = summary.check(data, submission, sources)
    assert [s["text"] for s in checked.sections["opening"]] == [f"One claim was paid {paid}."]
    assert checked.kept == 1 and checked.dropped == 4
    reasons = checked.sections["dropped_reasons"]
    assert "cites F9999, which is not a source" in reasons
    assert "cites nothing" in reasons
    assert sum("is not in a cited source" in r for r in reasons) == 2
    # Only the sources a kept sentence cites are stored with it.
    assert set(checked.sections["sources"]) == {claim.id}


def test_a_label_names_a_source_and_vouches_for_no_figure(db: Session) -> None:
    _, sources, claim = _with_claim(db)
    empty_year = next(
        s for s in sources.items.values() if s.kind == "grid" and s.text == "0 claims"
    )
    claims = [s for s in sources.items.values() if s.kind == "claim"][:2]
    found = re.search(r"date of loss (\d+ \w+ \d{4})", claim.text)
    assert found is not None

    def kept(text: str, cites: list[str]) -> bool:
        return summary.why_dropped({"text": text, "cites": cites}, sources) is None

    when = empty_year.label.split("from ")[1]  # "1 January 2024"
    year = when.split()[-1]
    assert kept(f"The policy year from {when} had 0 claims.", [empty_year.id])
    # The day in the label is not a count of claims.
    assert not kept(f"The policy year from {when} had 1 claim.", [empty_year.id])
    assert kept(f"No claims in {year}.", [empty_year.id])
    # Counts in words are checked too; a count may be the claims cited.
    assert not kept("Three claims were made.", [claim.id])
    assert kept(f"{len(claims)} claims were made.", [c.id for c in claims])
    assert kept(f"The loss was on {found.group(1)}.", [claim.id])
    assert not kept("The loss was on 2 February 1999.", [claim.id])
    number = claim.label.removeprefix("Claim ")
    assert kept(f"Claim {number} is listed.", [claim.id])
    assert not kept("Claim ZZ-99-12345 is listed.", [claim.id])


def test_a_line_that_was_not_requested_is_dropped(db: Session) -> None:
    submission, sources, claim = _with_claim(db)
    other = next(x for x in ("property", "excess", "commercial_auto") if x not in submission.lines)
    requested = submission.lines[0]
    sentence = {"text": "A claim is listed.", "cites": [claim.id]}
    data = _answer(
        sentence,
        lines=[
            {"line": other, "exposure": [sentence], "financials": [], "claims": [], "flags": []},
            {"line": requested, "exposure": [], "financials": [], "claims": [sentence],
             "flags": []},
        ],
    )  # fmt: skip
    checked = summary.check(data, submission, sources)
    assert [e["line"] for e in checked.sections["lines"]] == [requested]
    assert checked.dropped == 1


def test_writing_stores_it_logs_the_model_and_keeps_the_earlier_one(db: Session) -> None:
    submission, _, claim = _with_claim(db)
    model = Constructed(_answer({"text": "A claim is listed.", "cites": [claim.id]}))
    first = summary.write(db, submission, client=model)
    assert first.is_current and first.prompt_version == PROMPT_VERSION
    assert first.model == "constructed"
    # The model was given every source with its identifier, and no database id.
    assert f"[{claim.id}] {claim.label}: {claim.text}" in model.asked[0]
    assert str(submission.id) not in model.asked[0]
    second = summary.write(db, submission, client=model)
    db.refresh(first)
    assert not first.is_current and second.is_current
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.subject_id == second.id, ActivityEvent.action == "summary.written"
        )
    ).one()
    assert event.actor_type == ActorType.MODEL and event.actor_label == "constructed"
    assert event.details["prompt_version"] == PROMPT_VERSION


def test_nothing_kept_stores_nothing(db: Session) -> None:
    submission, _, _ = _with_claim(db)
    before = summary.current(db, submission)
    model = Constructed(_answer({"text": "Unfounded.", "cites": ["X1"]}))
    with pytest.raises(summary.NothingKept):
        summary.write(db, submission, client=model)
    assert summary.current(db, submission) is before


# -- staleness, the listener, no model -------------------------------------------------------


def test_reading_a_summary_marks_it_and_leaves_the_version_a_person_works_against(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _in_review(db)
    sic = next(
        source
        for source in summary.gather(db, submission).items.values()
        if source.kind == "fact" and source.ref.get("field") == "sic_code"
    )
    written = summary.write(
        db,
        submission,
        client=Constructed(_answer({"text": "A value is given.", "cites": [sic.id]})),
    )
    manager, colleague = sign_in("constance"), sign_in("priya")
    file = f"/api/submissions/{submission.id}"
    before = submission.version
    confirmed = client.post(f"/api/facts/{sic.ref['fact_id']}/confirm", headers=manager)
    assert confirmed.status_code == 200, confirmed.text
    drawn = client.get(file, headers=manager).json()["version"]
    assert drawn > before
    assert written.stale_since is None

    for reader in (colleague, manager):
        view = client.get(f"{file}/summary", headers=reader)
        assert view.json()["summary"]["stale_since"] is not None
        assert submission.version == drawn
    events = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.subject_id == written.id, ActivityEvent.action == "summary.stale"
        )
    ).all()
    assert len(events) == 1

    note = client.post(f"{file}/notes", headers=colleague, json={"text": "Please check the file."})
    assert note.status_code == 201
    refused = client.post(
        f"{file}/hand-off", headers={**manager, "X-Submission-Version": str(drawn)}, json={}
    )
    assert refused.status_code == 409
    assert refused.json()["code"] == "file_changed"
    fresh = client.get(file, headers=manager).json()
    assert fresh["stage"] == "in_review"
    accepted = client.post(
        f"{file}/hand-off",
        headers={**manager, "X-Submission-Version": str(fresh["version"])},
        json={},
    )
    assert accepted.json()["stage"] == "ready_for_rating"


def test_a_changed_cited_value_marks_it_written_before_the_change(db: Session) -> None:
    submission, sources, _ = _with_claim(db)
    fact = next(
        s for s in sources.items.values() if s.kind == "fact" and s.ref.get("field") == "sic_code"
    )
    other = next(
        s for s in sources.items.values() if s.kind == "fact" and s.ref.get("field") == "tax_id"
    )
    model = Constructed(_answer({"text": "A value is given.", "cites": [fact.id]}))
    written = summary.write(db, submission, client=model)
    # A value it does not cite changes: nothing.
    stored = db.get(Fact, uuid.UUID(other.ref["fact_id"]))
    assert stored is not None
    stored.value = "00-0000001"
    db.flush()
    summary.on_facts(db, submission, [_change(other, "00-0000001")])
    assert written.stale_since is None
    # The cited value changes: written before the change, and not rewritten.
    cited = db.get(Fact, uuid.UUID(fact.ref["fact_id"]))
    assert cited is not None
    cited.value = "9999"
    db.flush()
    summary.on_facts(db, submission, [_change(fact, "9999")])
    assert written.stale_since is not None
    assert summary.current(db, submission) is written
    assert "app.risk.summary:on_facts" in decisions.FACT_LISTENERS


def _change(source: summary.Source, value: Any) -> FactChange:
    ref = source.ref
    return FactChange(ref["subject_type"], ref["subject_id"], ref["field"], None, value,
                      "overridden", True)  # fmt: skip


def test_a_changed_score_or_a_hidden_finding_marks_it_too(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission, sources, _ = _with_claim(db)
    score = _source(sources, "score", "Triage")
    written = summary.write(
        db,
        submission,
        client=Constructed(_answer({"text": "Triage found it.", "cites": [score.id]})),
    )
    assert summary.changed_sources(db, submission, written) == []
    current = db.scalars(
        select(Score).where(Score.submission_id == submission.id, Score.is_current.is_(True))
    ).one()
    current.value = (current.value or Decimal(0)) + 1
    db.flush()
    # No fact changed: the card looks when it is read.
    body = client.get(f"/api/submissions/{submission.id}/summary", headers=sign_in("priya"))
    assert body.json()["summary"]["stale_since"] is not None

    # A finding a person hides.
    finding = next(
        (s for s in summary.gather(db, submission).items.values() if s.ref.get("finding_id")),
        None,
    )
    if finding is None:
        return  # the stand-in found nothing for this insured
    again = summary.write(
        db, submission, client=Constructed(_answer({"text": "Inspected.", "cites": [finding.id]}))
    )
    db.flush()
    hide = client.post(
        f"/api/submissions/{submission.id}/outside/findings/{finding.ref['finding_id']}/hide",
        headers=sign_in("priya"),
        json={"hidden": True, "reason": "Another firm"},
    )
    assert hide.status_code == 200
    assert again.stale_since is not None


def test_excluding_a_claim_marks_a_summary_citing_it_stale(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission, _, claim = _with_claim(db)
    written = summary.write(
        db, submission, client=Constructed(_answer({"text": "A claim.", "cites": [claim.id]}))
    )
    db.flush()
    response = client.post(
        f"/api/submissions/{submission.id}/claims/{claim.ref['loss_id']}/exclude",
        headers=sign_in("priya"),
        json={"excluded": True, "reason": "Not this insured's claim"},
    )
    assert response.status_code == 200
    assert written.stale_since is not None
    body = client.get(f"/api/submissions/{submission.id}/summary", headers=sign_in("priya"))
    assert body.json()["summary"]["stale_since"] is not None


def test_an_unusable_answer_on_entering_review_is_logged_not_raised(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    submission, _, _ = _with_claim(db)
    for found in db.scalars(
        select(SubmissionSummary).where(SubmissionSummary.submission_id == submission.id)
    ):
        found.is_current = False
    db.flush()
    monkeypatch.setattr(
        llm, "get_client", lambda: Constructed(_answer({"text": "Unfounded.", "cites": ["X1"]}))
    )
    summary.on_stage(db, submission, Move(Stage.TRIAGED, Stage.IN_REVIEW))
    assert summary.current(db, submission) is None
    assert db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "summary.not_written",
        )
    ).one()


def test_entering_review_writes_it_once(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    submission, _, claim = _with_claim(db)
    for found in db.scalars(
        select(SubmissionSummary).where(SubmissionSummary.submission_id == submission.id)
    ):
        found.is_current = False
    db.flush()
    model = Constructed(_answer({"text": "A claim.", "cites": [claim.id]}))
    monkeypatch.setattr(llm, "get_client", lambda: model)
    move = Move(Stage.TRIAGED, Stage.IN_REVIEW)
    summary.on_stage(db, submission, move)
    summary.on_stage(db, submission, move)
    assert len(model.asked) == 1
    assert summary.current(db, submission) is not None
    summary.on_stage(db, submission, Move(Stage.CLEARED, Stage.TRIAGED))
    assert len(model.asked) == 1


def test_no_model_configured_gives_no_summary_and_no_error(
    client: TestClient, sign_in: SignIn, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    submission = _in_review(db)
    for found in db.scalars(
        select(SubmissionSummary).where(SubmissionSummary.submission_id == submission.id)
    ):
        found.is_current = False
    db.flush()
    monkeypatch.setattr(llm, "get_client", lambda: llm.NoModelClient("none"))
    summary.on_stage(db, submission, Move(Stage.TRIAGED, Stage.IN_REVIEW))
    assert summary.current(db, submission) is None
    headers = sign_in("priya")
    body = client.get(f"/api/submissions/{submission.id}/summary", headers=headers).json()
    assert body == {
        "model_configured": False,
        "summary": None,
        "requested_by": None,
        "my_feedback": None,
        "earlier": 0,
    }
    asked = client.post(f"/api/submissions/{submission.id}/summary", headers=headers)
    assert asked.status_code == 409
    assert "No language model is configured" in asked.json()["detail"]


def test_a_person_has_it_written_again(
    client: TestClient, sign_in: SignIn, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    submission, _, claim = _with_claim(db)
    model = Constructed(_answer({"text": "A claim.", "cites": [claim.id]}))
    monkeypatch.setattr(llm, "get_client", lambda: model)
    monkeypatch.setattr(llm, "status", lambda: "configured")
    response = client.post(f"/api/submissions/{submission.id}/summary", headers=sign_in("dexter"))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["model_configured"] is True
    dexter = next(
        u for u in db.scalars(select(User)) if RoleKey.UNDERWRITING_ASSISTANT in u.role_keys
    )
    assert body["requested_by"] == dexter.name
    assert body["summary"]["sections"]["opening"][0]["cites"] == [claim.id]
    assert (
        body["summary"]["sections"]["sources"][claim.id]["ref"]["loss_id"] == claim.ref["loss_id"]
    )
    refused = client.post(f"/api/submissions/{submission.id}/summary", headers=sign_in("ignatius"))
    assert refused.status_code == 403


# -- a recorded response ---------------------------------------------------------------------

RECORDINGS = Path(get_settings().model_recordings_dir)
# Record again with SUMMARY_RECORD=1 and the owner's key in SUMMARY_RECORD_KEY or .env (the
# "Measure extraction accuracy" workflow does it with the key from Key Vault); otherwise
# replay only.
RECORD = os.environ.get("SUMMARY_RECORD") == "1"


def _recorded() -> llm.ModelClient:
    settings = get_settings()
    live: llm.ModelClient | None = None
    if RECORD:
        from dotenv import dotenv_values

        # Its own name: the test setup blanks ANTHROPIC_API_KEY so no test calls a model.
        key = os.environ.get("SUMMARY_RECORD_KEY") or dotenv_values(
            Path(__file__).resolve().parents[2] / ".env"
        ).get("ANTHROPIC_API_KEY")
        assert key, "SUMMARY_RECORD needs SUMMARY_RECORD_KEY, or ANTHROPIC_API_KEY in .env"
        live = llm.AnthropicModelClient(key, settings.model_name, settings.model_effort)
    return llm.RecordedModelClient(RECORDINGS, settings.model_name, live)


def _every(sections: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = (
        sections["opening"]
        + sections["missing"]
        + [s for line in sections["lines"] for key in summary.SECTIONS for s in line[key]]
    )
    return found


@pytest.mark.parametrize("position", [0, 1])
def test_a_recorded_summary_replays_and_passes_its_checks(db: Session, position: int) -> None:
    submission = db.scalars(
        select(Submission).where(Submission.stage == Stage.IN_REVIEW).order_by(Submission.reference)
    ).all()[position]
    # The seed wrote it from the same recording; write it again from the submission as is.
    written = summary.write(db, submission, client=_recorded())
    sections = written.sections
    assert sections["opening"], sections
    sources = summary.gather(db, submission)
    every = _every(sections)
    for sentence in every:
        assert summary.why_dropped(sentence, sources) is None
    assert set(sections["sources"]) == {c for s in every for c in s["cites"]}
    assert written.written_at <= datetime.now(UTC)


def test_a_record_named_by_number_in_a_cited_label_is_a_name(db: Session) -> None:
    sources = summary.Sources()
    count = sources.add("F", "fact", "Vehicle group 2: count", "5 (proposed)")
    other = sources.add("F", "fact", "Vehicle group 1: count", "10 (proposed)")

    def kept(text: str, cites: list[str]) -> bool:
        return summary.why_dropped({"text": text, "cites": cites}, sources) is None

    assert kept("Vehicle group 2 has 5 vehicles.", [count.id])
    assert not kept("Vehicle group 3 has 5 vehicles.", [count.id])
    assert not kept("Vehicle group 2 has 10 vehicles.", [count.id])
    assert kept("Vehicle group 1 has 10 vehicles.", [other.id])


def test_the_gaps_found_in_the_checks_are_closed(db: Session) -> None:
    _, sources, claim = _with_claim(db)
    found = re.search(r"paid (\$[\d,]+)", claim.text)
    assert found is not None
    paid = found.group(1)
    number = claim.label.removeprefix("Claim ")

    def kept(text: str, cites: list[str]) -> bool:
        return summary.why_dropped({"text": text, "cites": cites}, sources) is None

    # A reference is matched whole: part of a cited claim number is not one.
    assert not kept(f"Claim {number[:6]} is listed.", [claim.id])
    # A sign that turns the figure round is caught.
    assert kept(f"It was paid {paid}.", [claim.id])
    assert not kept(f"It was paid -{paid}.", [claim.id])
    # Short and lower-case month names are dates too.
    assert not kept("The loss was in Apr 1999.", [claim.id])
    assert not kept("The loss was on 3 apr 1999.", [claim.id])
    loss = re.search(r"date of loss (\d+) (\w+) (\d{4})", claim.text)
    assert loss is not None
    assert kept(f"The loss was in {loss[2][:3].lower()} {loss[3]}.", [claim.id])
    # A rounded figure does not equal its source.
    exact = Decimal(paid.strip("$").replace(",", ""))
    if exact % 1000:
        assert not kept(f"It was paid ${exact / 1000:.0f} thousand.", [claim.id])


def test_a_summary_needs_an_opening(db: Session) -> None:
    submission, _, claim = _with_claim(db)
    answer = _answer(missing=[{"text": "A claim is listed.", "cites": [claim.id]}])
    with pytest.raises(summary.NothingKept):
        summary.write(db, submission, client=Constructed(answer))


def test_a_corrected_claim_number_marks_it_stale(db: Session) -> None:
    submission, _, claim = _with_claim(db)
    written = summary.write(
        db, submission, client=Constructed(_answer({"text": "A claim.", "cites": [claim.id]}))
    )
    loss = next(c for c in submission.losses if str(c.id) == claim.ref["loss_id"])
    loss.claim_number = "ZZ-00-00001"
    db.flush()
    assert summary.changed_sources(db, submission, written) == [claim.id]


def test_a_rule_that_fired_on_two_lines_is_a_source_for_each(db: Session) -> None:
    submission, _, _ = _with_claim(db)
    score = db.scalars(
        select(Score).where(Score.submission_id == submission.id, Score.is_current.is_(True))
    ).one()
    rows = score.factors["lines"]
    entry = {
        "rule_id": "r1",
        "name": "Shared",
        "word": "Note",
        "message": "Both",
        "outcome": "comment",
    }
    factors = dict(score.factors)
    factors["lines"] = [{**row, "rules": [entry]} for row in rows]
    score.factors = factors
    db.flush()
    rules = [
        s for s in summary.gather(db, submission).items.values() if s.ref.get("rule_id") == "r1"
    ]
    assert len(rules) == len(rows)
    assert len({s.label for s in rules}) == len(rows)


def test_a_negative_amount_keeps_its_sign_and_an_identifier_alone_is_empty() -> None:
    assert summary.money(Decimal("-1234")) == "-$1,234"
    sources = summary.Sources()
    debit = sources.add("C", "claim", "Claim ZZ-1", f"paid {summary.money(Decimal('-1234'))}")

    def kept(text: str) -> bool:
        return summary.why_dropped({"text": text, "cites": [debit.id]}, sources) is None

    assert kept("It was paid -$1,234.")
    assert not kept("It was paid $1,234.")
    assert summary.why_dropped({"text": "[C1]", "cites": [debit.id]}, sources) == "empty"


def test_a_vehicle_named_in_a_sentence_must_be_the_one_it_cites() -> None:
    sources = summary.Sources()
    a = sources.add("F", "fact", "Vehicle 1FTFW1E50NFA00001: model year", "2015 (proposed)")
    b = sources.add("F", "fact", "Vehicle 3C6UR5CL2KG000002: model year", "2020 (proposed)")

    def kept(text: str, cites: list[str]) -> bool:
        return summary.why_dropped({"text": text, "cites": cites}, sources) is None

    assert kept("Vehicle 1FTFW1E50NFA00001 is a 2015 model.", [a.id])
    assert not kept("Vehicle 3C6UR5CL2KG000002 is a 2015 model.", [a.id])  # the other one
    assert not kept("Vehicle 9ZZZZ9ZZZZZ999999 is a 2015 model.", [a.id])  # no such vehicle
    assert kept("Vehicle 3C6UR5CL2KG000002 is a 2020 model.", [b.id])


# -- the numbers set apart in a sentence (depth contract 19, K10 and K11) ----


def _shown(sentence: dict[str, Any]) -> list[str]:
    """The numbers of a kept sentence, as the screen slices them out of its text."""
    return [sentence["text"][n["start"] : n["end"]] for n in sentence["numbers"]]


def test_every_number_the_check_matched_is_set_apart_where_it_stands() -> None:
    sources = summary.Sources()
    building = sources.add(
        "F",
        "fact",
        "Location 1, building 1: year built",
        "1962 (proposed)",
    )
    stories = sources.add("F", "fact", "Location 1, building 1: stories", "4 (proposed)")
    area = sources.add("F", "fact", "Location 1, building 1: square feet", "104200 (proposed)")
    claim = sources.add(
        "C",
        "claim",
        "Claim AB-21-00017",
        "general liability, date of loss 14 March 2024, open, paid $12,500, reserved -$1,234",
    )
    score = sources.add("S", "score", "Triage", "score 52, tier adverse")
    data = _answer(
        {
            "text": "Location 1, building 1 [F1] was built in 1962, has 4 stories and"
            " 104200 square feet.",
            "cites": [building.id, stories.id, area.id],
        },
        {
            "text": "Claim AB-21-00017, with a loss on 14 March 2024, was paid $12,500 and"
            " reserved -$1,234 over the five policy years.",
            "cites": [claim.id],
        },
        {
            "text": "Triage gave a score of 52, tier adverse, on one claim.",
            "cites": [score.id, claim.id],
        },
    )
    submission = type("S", (), {"lines": []})()
    checked = summary.check(data, submission, sources)
    opening = checked.sections["opening"]
    assert checked.dropped == 0, checked.sections["dropped_reasons"]
    # Positions are in the text as shown, with the identifier the model wrote taken out.
    assert "[F1]" not in opening[0]["text"]
    assert _shown(opening[0]) == ["1962", "4", "104200"]
    # A date, a reference and the fixed period stay plain; a sign and a dollar go with it.
    assert _shown(opening[1]) == ["$12,500", "-$1,234"]
    # A number in words is set apart too.
    assert _shown(opening[2]) == ["52", "one"]
    for sentence in opening:
        assert sentence["numbers"] == sorted(sentence["numbers"], key=lambda n: n["start"])


def test_a_record_named_by_number_stays_plain_only_when_a_cited_label_names_it() -> None:
    sources = summary.Sources()
    count = sources.add("F", "fact", "Vehicle group 2: count", "5 (proposed)")
    labels = [(count.label, count.text)]

    def marked(text: str, labels: list[tuple[str, str]]) -> list[str]:
        return [text[n["start"] : n["end"]] for n in summary.numbers(text, labels)]

    assert marked("Vehicle group 2 has 5 vehicles.", labels) == ["5"]
    # Named by no cited label, the record's number is read as a figure (and the check
    # drops a sentence whose figure no cited source holds).
    assert marked("Vehicle group 2 has 5 vehicles.", []) == ["2", "5"]
    # A comma after a figure ends the clause, not the figure; a scale word is part of it.
    # A year that is only a cited date's year is a date and stays plain; a year that is a
    # cited value (a year built) is a number and stands out (K10).
    dated = [("Claim AB-1", "date of loss 14 March 2024, paid $1,200"), ("Year built", "1962")]
    assert marked("A loss in 2024 was paid $1,200; it was built in 1962.", dated) == [
        "$1,200",
        "1962",
    ]
    # A code cited in digits alone is a reference, not a quantity: it stays plain (K10).
    naics = [("Insured: NAICS code", "722511 (proposed)"), ("Insured: annual revenue", "$722,511")]
    assert marked("The NAICS code is 722511 and revenue is $722,511.", naics) == ["$722,511"]
    assert marked("Sales were $4.6 million, and payroll 1,200,000, in all.", []) == [
        "$4.6 million",
        "1,200,000",
    ]


def test_a_summary_kept_before_the_positions_were_held_is_marked_on_reading(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    submission, _, claim = _with_claim(db)
    found = re.search(r"paid (\$[\d,]*\d)", claim.text)
    assert found is not None
    written = summary.write(
        db,
        submission,
        client=Constructed(
            _answer({"text": f"One claim was paid {found[1]}.", "cites": [claim.id]})
        ),
    )
    # As a summary kept before: no positions held with its sentences.
    written.sections = {
        **written.sections,
        "opening": [
            {k: v for k, v in s.items() if k != "numbers"} for s in written.sections["opening"]
        ],
    }
    db.flush()
    response = client.get(f"/api/submissions/{submission.id}/summary", headers=sign_in("dexter"))
    assert response.status_code == 200, response.text
    sentence = response.json()["summary"]["sections"]["opening"][0]
    # "One" is a number in words, matched to the one claim the sentence cites.
    assert _shown(sentence) == ["One", found[1]]
    # The stored summary is left as it was: marking it is a reading.
    db.refresh(written)
    assert "numbers" not in written.sections["opening"][0]


# -- the summary says less (depth contract 19, K12) -----------------


def test_a_sentence_past_its_part_limit_is_dropped_and_counted(db: Session) -> None:
    submission, sources, claim = _with_claim(db)
    found = re.search(r"paid (\$[\d,]*\d)", claim.text)
    assert found is not None
    line = next(iter(submission.lines))
    one = {"text": f"A claim was paid {found[1]}.", "cites": [claim.id]}
    bad = {"text": "It cites nothing real.", "cites": ["X9"]}
    data = _answer(
        bad,
        *[one] * 4,
        lines=[
            {
                "line": line,
                "exposure": [one] * 3,
                "financials": [one] * 2,
                "claims": [one] * 5,
                "flags": [one] * 4,
            }
        ],
        missing=[one] * 5,
    )
    checked = summary.check(data, submission, sources)
    sections = checked.sections
    # The opening three, a line's exposure and financials two each, its claims three; flags
    # and what is missing have no limit (K12).
    assert len(sections["opening"]) == 3
    kept = sections["lines"][0]
    assert [len(kept[s]) for s in summary.SECTIONS] == [2, 2, 3, 4]
    assert len(sections["missing"]) == 5
    # Dropped after the checks, in order, and counted as a sentence that fails one is.
    reasons = sections["dropped_reasons"]
    assert reasons[0] == "cites X9, which is not a source"
    words = summary._line(line).lower()
    assert reasons.count("past the limit of 3 sentences for the opening") == 1
    assert reasons.count(f"past the limit of 2 sentences for the exposure of {words}") == 1
    assert reasons.count(f"past the limit of 3 sentences for the claims of {words}") == 2
    assert checked.dropped == len(reasons) == 5
    assert checked.kept == 3 + 2 + 2 + 3 + 4 + 5

    # A line named twice is one line under one limit: its parts do not get two.
    again = summary.check(
        _answer(
            one,
            lines=[
                {"line": line, "exposure": [one] * 2, "financials": [], "claims": [], "flags": []}
            ]
            * 2,
        ),
        submission,
        sources,
    )
    assert len(again.sections["lines"]) == 1
    assert len(again.sections["lines"][0]["exposure"]) == 2
    assert again.dropped == 2


# The example the owner judges Part 2 on: a file asking for general liability, excess and
# property (the owner's was Ironvale Builders Group LLC, triaged in the seed and moved to
# review by its underwriter), and the one such file the seed puts in review.
EXAMPLES = ["Ironvale Builders Group LLC", "Yarrowdale Assurance Partners LLC"]


@pytest.mark.parametrize("insured", EXAMPLES)
def test_the_recorded_example_says_less(db: Session, insured: str, dataset: Dataset) -> None:
    from app.models import IngestionDelivery, Insured
    from app.workflow import triage as triage_actions

    submission = db.scalars(
        select(Submission)
        .join(Insured)
        .where(
            Insured.legal_name == insured,
            Submission.stage.in_((Stage.TRIAGED, Stage.IN_REVIEW)),
        )
    ).one()
    # The recording names the delivery as it arrived in the sample book's year,
    # before delivery numbers restarted in January.
    delivered = db.scalars(
        select(Submission.id)
        .join(IngestionDelivery, IngestionDelivery.submission_id == Submission.id)
        .order_by(Submission.reference)
    ).all()
    if submission.id in delivered:
        number = len(dataset.submissions) + delivered.index(submission.id) + 1
        submission.reference = f"SUB-{dataset.as_of.year}-{number:05d}"
    if submission.stage == Stage.TRIAGED:
        priya = db.scalars(select(User).where(User.name == "Priya Venkataraman")).one()
        triage_actions.move_to_review(db, submission, priya, None)
        db.flush()
    written = summary.write(db, submission, client=_recorded())
    sections = written.sections
    assert written.prompt_version == PROMPT_VERSION
    sources = summary.gather(db, submission)
    every = _every(sections)
    # Every kept sentence still passes its checks and leads to its sources.
    for sentence in every:
        assert summary.why_dropped(sentence, sources) is None
        assert sentence["cites"]
    assert len(sections["opening"]) <= 3
    # The opening names the lines and the effective date, not the limits.
    from app.enums import Line
    from app.key_figures import ASKED_FOR

    coverage = submission.requested_coverage or {}
    limits = {
        Decimal(str(value))
        for line, pairs in ASKED_FOR.items()
        if line != Line.PROPERTY  # property asks no limit, only its deductible
        for key, _ in pairs
        if (value := (coverage.get(line.value) or {}).get(key)) not in (None, "")
    }
    # Compared by value, as the check reads a figure ("$1,000,000", "$1 million", "1M").
    said = {f.value for s in sections["opening"] for f in summary.figures(s["text"])}
    assert not limits & said, sections["opening"]
    # No sentence gives a building's values one by one.
    for location in submission.locations:
        for building in location.buildings:
            values = {
                Decimal(v)
                for v in (
                    building.building_value,
                    building.contents_value,
                    building.business_income_value,
                )
                if v is not None
            }
            for sentence in every:
                stated = {f.value for f in summary.figures(sentence["text"])}
                assert len(values & stated) < 2, sentence["text"]


def test_a_summary_kept_under_summary_3_stays_until_a_person_writes_it_again(
    db: Session, client: TestClient, sign_in: SignIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    submission, _, claim = _with_claim(db)
    found = re.search(r"paid (\$[\d,]*\d)", claim.text)
    assert found is not None
    earlier = summary.write(
        db,
        submission,
        client=Constructed(_answer({"text": f"A claim was paid {found[1]}.", "cites": [claim.id]})),
    )
    earlier.prompt_version = "summary-3"
    db.flush()
    # Reading it, and the scheduled work's pass over stale summaries, leave it as it is:
    # nothing rewrites the book unseen (K12).
    response = client.get(f"/api/submissions/{submission.id}/summary", headers=sign_in("priya"))
    assert response.json()["summary"]["prompt_version"] == "summary-3"
    assert summary.mark_if_changed(db, submission) is False
    model = Constructed(_answer())
    monkeypatch.setattr(llm, "get_client", lambda: model)
    from app.models import Organisation

    organisation = db.get_one(Organisation, submission.organisation_id)
    summary.rewrite_stale(db, organisation, date.today())
    assert model.asked == []
    assert summary.current(db, submission) is earlier
    assert earlier.prompt_version == "summary-3"


def test_only_a_summary_kept_within_the_limits_is_said_to_be(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    submission, _, claim = _with_claim(db)
    found = re.search(r"paid (\$[\d,]*\d)", claim.text)
    assert found is not None
    written = summary.write(
        db,
        submission,
        client=Constructed(_answer({"text": f"A claim was paid {found[1]}.", "cites": [claim.id]})),
    )
    # Read from the prompt it was written under, so a summary-4 or later summary kept before
    # this was read says so too; nothing is stored for it.
    assert "limited" not in written.sections
    url = f"/api/submissions/{submission.id}/summary"
    shown = client.get(url, headers=sign_in("priya")).json()["summary"]
    assert shown["prompt_version"] == "summary-6"
    assert shown["sections"]["limited"] is True
    # One kept before the limits (K12) was kept under none: the screen must not say it was.
    written.prompt_version = "summary-3"
    db.flush()
    shown = client.get(url, headers=sign_in("priya")).json()["summary"]
    assert shown["sections"]["limited"] is False
    assert "limited" not in written.sections
