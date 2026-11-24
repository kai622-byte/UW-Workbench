"""The checks of a finding (depth contract 17, A12) and of a web finding (A14): code
resolves every side against what the run was given, and nothing else."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import pytest
from app.agent import checks
from app.agent.ledger import Ledger
from app.enums import AgentKind, AgentRunStatus, Evidence, RoleKey
from app.models import AgentRun, Fact, OutsideDataResult, User
from app.outside import web
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_evals.agent_replay import MARKS, RECORDINGS, replay_submission, skill_files

PAGE = "Number of power units: 14\nRadius of operation: 200 miles"


def ledger_with_page() -> Ledger:
    ledger = Ledger()
    ledger.issue("document", "doc-1", "application.pdf")
    ledger.pages[("D1", 1)] = PAGE
    return ledger


def side(**given: Any) -> dict[str, Any]:
    return {"label": "A side", **given}


def check(db: Session, ledger: Ledger, **given: Any) -> checks.Side:
    org = db.scalars(select(User.organisation_id).limit(1)).one()
    return checks.check_side(db, org, ledger, side(**given))


def test_an_exact_quote_is_verified(db: Session) -> None:
    found = check(
        db, ledger_with_page(), document="D1", page=1, quote="Number of power units: 14", value=14
    )
    assert found.evidence == Evidence.VERIFIED


def test_case_and_spacing_aside_the_quote_is_on_its_page(db: Session) -> None:
    found = check(
        db,
        ledger_with_page(),
        document="D1",
        page=1,
        quote="number of  power\nunits: 14",
        value="14",
    )
    assert found.evidence == Evidence.VERIFIED


@pytest.mark.parametrize(
    ("given", "why"),
    [
        (
            {"document": "D1", "page": 1, "quote": "Number of power units: 19", "value": 19},
            "not on page 1",
        ),
        (
            {"document": "D1", "page": 2, "quote": "Number of power units: 14", "value": 14},
            "not read",
        ),
        (
            {"document": "D7", "page": 1, "quote": "Number of power units: 14", "value": 14},
            "No document D7",
        ),
        ({"reference": "F9"}, "Nothing called F9"),
        (
            {"document": "D1", "page": 1, "quote": "Number of power units: 14", "value": 41},
            "not in the quoted",
        ),
    ],
)
def test_what_the_run_was_not_given_is_source_not_found(
    db: Session, given: dict[str, Any], why: str
) -> None:
    found = check(db, ledger_with_page(), **given)
    assert found.evidence == Evidence.NOT_FOUND
    assert why in (found.why or "")


def test_a_facts_value_comes_from_the_fact(db: Session) -> None:
    fact = db.scalars(select(Fact).where(Fact.value.is_not(None)).limit(1)).one()
    ledger = Ledger()
    # The value is the one the run was given, read by code, never the model's.
    ref = ledger.issue("fact", str(fact.id), "A fact", record_id=fact.id, value=fact.value)
    found = check(db, ledger, reference=ref, value="what the model said")
    assert found.evidence == Evidence.VERIFIED
    assert found.value == fact.value
    assert "changed_since_read" not in found.source


def test_a_side_with_no_source_is_unevidenced_and_the_finding_is_the_weakest() -> None:
    assert checks.weakest([Evidence.VERIFIED, Evidence.UNEVIDENCED]) == Evidence.UNEVIDENCED
    assert checks.weakest([Evidence.UNEVIDENCED, Evidence.NOT_FOUND]) == Evidence.NOT_FOUND
    assert checks.weakest([Evidence.VERIFIED, Evidence.VERIFIED]) == Evidence.VERIFIED


# -- A14 ------------------------------------------------------------------------------------------

URL = "https://carrier-registry.example/carriers/harbor-line-freight"


def _run(db: Session) -> AgentRun:
    submission = replay_submission(db)
    run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=next(
            u for u in db.scalars(select(User)) if RoleKey.UNDERWRITER in u.role_keys
        ).id,
        status=AgentRunStatus.WORKING,
        run_cap=Decimal("3.00"),
        steps={},
    )
    db.add(run)
    db.flush()
    return run


def _searched(ledger: Ledger, *, read: bool = True) -> Ledger:
    ledger.searched(
        "e1",
        "Harbor Line Freight",
        [{"url": URL, "title": "Harbor Line Freight LLC - Registry", "extract": "x"}],
        "t",
    )
    if read:
        ledger.read("e2", URL, "Power units: 19\nDrivers: 22", None, "t")
    return ledger


def found(**given: Any) -> dict[str, Any]:
    return {
        "outcome": "found",
        "question": "Power units?",
        "url": URL,
        "title": "Harbor Line Freight LLC - Registry",
        "quote": "Power units: 19",
        "about": "Harbor Line Freight LLC",
        "is_insured": True,
        "statement": "The registry lists 19 power units.",
        **given,
    }


def test_words_on_a_returned_page_are_verified_and_the_title_checked(db: Session) -> None:
    finding, words = web.record(db, _run(db), _searched(Ledger()), found())
    assert finding is not None and finding.details["evidence"] == "verified"
    assert finding.details["title_checked"] is True
    assert "words are on the page" in words


def test_words_on_no_returned_page_are_source_not_found(db: Session) -> None:
    finding, words = web.record(db, _run(db), _searched(Ledger()), found(quote="Power units: 40"))
    assert finding is not None and finding.details["evidence"] == "not_found"
    assert "counts for nothing" in words
    unread, _ = web.record(db, _run(db), _searched(Ledger(), read=False), found())
    assert unread is not None and unread.details["evidence"] == "not_found"


def test_a_title_not_in_the_search_results_is_said(db: Session) -> None:
    finding, words = web.record(db, _run(db), _searched(Ledger()), found(title="Another title"))
    assert finding is not None and finding.details["title_checked"] is False
    assert "title is not the one the search gave" in words


def test_a_page_read_without_a_search_has_no_title_on_record(db: Session) -> None:
    ledger = Ledger()
    ledger.read("e2", URL, "Power units: 19", None, "t")
    finding, _ = web.record(db, _run(db), ledger, found())
    assert finding is not None and finding.details["title"] is None
    assert finding.details["title_checked"] is None


def test_nothing_found_needs_a_search_that_answered(db: Session) -> None:
    run = _run(db)
    with pytest.raises(web.Refused):
        web.record(db, run, Ledger(), {"outcome": "nothing_found", "question": "Inspections?"})
    refused = Ledger()
    refused.searched("e1", "x", [], "t", error="no host allowed")
    with pytest.raises(web.Refused):
        web.record(db, run, refused, {"outcome": "nothing_found", "question": "Inspections?"})
    none, words = web.record(
        db, run, _searched(Ledger()), {"outcome": "nothing_found", "question": "Inspections?"}
    )
    assert none is None and "nothing found" in words.lower()
    result = db.get_one(OutsideDataResult, run.web_result_id)
    assert result.payload is not None
    assert result.payload["answers"][0]["outcome"] == "nothing_found"
    assert not result.synthetic and result.connector == "managed-agents-web"


def test_not_reached_needs_the_failed_reading_on_record(db: Session) -> None:
    run = _run(db)
    with pytest.raises(web.Refused):
        web.record(
            db,
            run,
            _searched(Ledger()),
            {"outcome": "not_reached", "question": "Registry?", "url": URL},
        )
    ledger = Ledger()
    ledger.read("e3", URL, None, "url_not_allowed", "t")
    none, _ = web.record(
        db, run, ledger, {"outcome": "not_reached", "question": "Registry?", "url": URL}
    )
    assert none is None


# -- the recordings ------------------------------------------------------------------------------


def test_every_recording_carries_its_mark() -> None:
    files = sorted(RECORDINGS.glob("*.json"))
    assert files
    for path in files:
        recording = json.loads(path.read_text())
        assert recording.get("mark") in MARKS, path.name
        assert recording.get("about"), path.name
        if recording["mark"] == "edited":
            assert "changed" in recording["about"].lower(), f"{path.name} says what was changed"
    assert (RECORDINGS / "README.md").exists()


def test_a_fact_made_here_is_never_written_by_a_check(db: Session) -> None:
    """The checks read; nothing they do adds or changes a fact."""
    before = db.scalar(select(Fact.id).order_by(Fact.id.desc()).limit(1))
    check(
        db, ledger_with_page(), document="D1", page=1, quote="Number of power units: 14", value=14
    )
    assert db.scalar(select(Fact.id).order_by(Fact.id.desc()).limit(1)) == before


def test_a_check_writes_no_fact(db: Session) -> None:
    from sqlalchemy import func

    before = db.scalar(select(func.count(Fact.id)))
    check(
        db, ledger_with_page(), document="D1", page=1, quote="Number of power units: 14", value=14
    )
    assert db.scalar(select(func.count(Fact.id))) == before


def test_a_few_characters_are_not_a_quote(db: Session) -> None:
    found = check(db, ledger_with_page(), document="D1", page=1, quote="14", value=14)
    assert found.evidence == Evidence.NOT_FOUND and "Too few words" in (found.why or "")


def test_words_are_matched_whole() -> None:
    assert not checks.value_in_quote(False, "The insured is not known to the registry")
    assert checks.value_in_quote(False, "Hazardous materials: No")
    assert checks.value_in_quote("Galveston", "400 Pier Road, Galveston, TX")


@pytest.mark.parametrize("evidence", ["not_found", "verified"])
def test_a_web_finding_counts_on_a_side_only_where_its_words_checked(
    db: Session, evidence: str
) -> None:
    ledger = Ledger()
    ref = ledger.issue(
        "web", "w", "web: page", value="Power units: 19", evidence=evidence, source="web"
    )
    found = check(db, ledger, reference=ref)
    assert found.evidence == (Evidence.VERIFIED if evidence == "verified" else Evidence.NOT_FOUND)
    if evidence == "verified":
        assert found.value == "Power units: 19"  # the checked words, not the sentence


def test_a_web_address_is_http_or_https(db: Session) -> None:
    with pytest.raises(web.Refused):
        web.record(db, _run(db), _searched(Ledger()), found(url="ftp://carrier-registry.example/x"))


def test_a_side_citing_a_hazard_finding_a_person_hid_does_not_check(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A hidden finding counts for nothing, whatever source it came from: the hazard
    findings of the property grades are issued hidden as the others are."""
    import uuid
    from types import SimpleNamespace

    from app.agent import tools
    from app.agent.tools import reading
    from app.agent.tools.base import ToolContext

    submission = replay_submission(db)
    underwriter = next(u for u in db.scalars(select(User)) if RoleKey.UNDERWRITER in u.role_keys)
    run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.PROPERTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=underwriter.id,
        status=AgentRunStatus.WORKING,
        run_cap=Decimal("3.00"),
        steps={},
    )
    db.add(run)
    db.flush()
    hazard = SimpleNamespace(
        id=uuid.uuid4(), summary="Flood zone AE", kind="flood", source=None, hidden=True
    )
    premises = SimpleNamespace(
        number=1, location_id=uuid.uuid4(), grades={}, unknown={}, findings=[hazard]
    )
    monkeypatch.setattr(
        reading,
        "grades",
        lambda *_: SimpleNamespace(
            has_property=True,
            status="returned",
            source_name="Public hazards",
            synthetic=True,
            by_premises=[premises],
        ),
    )
    ledger = Ledger()
    ctx = ToolContext(
        db=db,
        run_id=run.id,
        organisation_id=run.organisation_id,
        submission_id=submission.id,
        user_id=underwriter.id,
        agent=run.agent,
        skill_version_id=run.skill_version_id,
        web_enabled=False,
        ledger=ledger,
        model="claude-opus-5-5",
    )
    answer = tools.call(ctx, "get_outside_findings", {"page": 1})
    [item] = [i for i in json.loads(answer.text)["items"] if i.get("summary") == "Flood zone AE"]
    assert item["hidden"] is True
    found = check(db, ledger, reference=item["finding"])
    assert found.evidence == Evidence.NOT_FOUND
    assert "hidden by a person" in (found.why or "")


def test_a_flag_on_a_web_finding_checks_against_the_words_on_its_page_alone() -> None:
    """A15: a flag rests on words on a page, never on the agent's own sentence, title or
    question, which sit beside the checked words on the same finding."""
    from app.guide import spotting
    from app.models import OutsideFinding

    found = OutsideFinding(
        kind="web",
        summary="The site says the fleet has 40 power units.",
        details={
            "quote": "Power units: 19",
            "evidence": "verified",
            "title_given": "Fleet of 40 trucks",
            "question": "How many power units?",
        },
    )
    assert spotting._verified(found, "Power units: 19") == Evidence.VERIFIED
    assert spotting._verified(found, "the fleet has 40 power units") == Evidence.NOT_FOUND
    assert spotting._verified(found, "Fleet of 40 trucks") == Evidence.NOT_FOUND
    no_quote = OutsideFinding(kind="web", summary="Power units: 19", details={})
    assert spotting._verified(no_quote, "Power units: 19") == Evidence.NOT_FOUND
    # Any other outside finding is checked as before, on its summary and details.
    other = OutsideFinding(kind="flood", summary="Flood zone AE", details={"zone": "AE"})
    assert spotting._verified(other, "Flood zone AE") == Evidence.VERIFIED


def test_a_side_citing_a_losss_paid_figure_and_date_is_stored_as_json(db: Session) -> None:
    """The loss tool gives the ledger decimals and dates; a side citing them is stored in
    JSON, money as a string (never a float) and a date as an ISO date."""
    from datetime import date

    ledger = Ledger()
    ref = ledger.issue(
        "loss",
        "claim:1",
        "Claim C-1",
        value={"paid": Decimal("12500.00"), "date_of_loss": date(2025, 3, 4)},
    )
    paid = check(db, ledger, reference=ref, part="paid")
    when = check(db, ledger, reference=ref, part="date_of_loss")
    assert paid.evidence == when.evidence == Evidence.VERIFIED
    stored = [paid.stored(), when.stored()]
    json.dumps(stored)  # what the JSONB column is given
    assert [s["value"] for s in stored] == ["12500.00", "2025-03-04"]


def test_a_side_leads_to_a_topic_that_exists_or_to_its_page() -> None:
    from app.agent import shapes

    assert shapes._link({"kind": "loss"}) == {"link": {"topic": "loss_runs"}}
    assert shapes._link({"kind": "fact", "document_id": "d-1", "page": 2}) == {
        "link": {"document_id": "d-1", "page": 2}
    }
    assert shapes._link({"kind": "fact"}) == {"link": {"topic": "overview"}}
