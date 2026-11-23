"""The web, as an underwriter agent's run searched it (depth contract 17, A14).

Not a source a person asks (`SOURCES` does not hold it): the searching runs at the
model's provider, inside a run. This writes the run's one `outside_data_result` of source
`web` (connector `managed-agents-web`, never synthetic; `payload` holds the searches made
and the pages read, with their addresses and times) and each `outside_finding` of kind
`web` after its check: the words must be on a page the run's record says the page
reading returned, and the title is checked against the search results. "Nothing found"
and "not reached" are kept in the payload with the question searched on, never as a
finding (amendment point 3), and only where the record shows the search, or the page
reading that failed. Which web findings are current follows their run (points 2, 3).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.checks import long_enough, quote_on_page
from app.agent.ledger import Ledger
from app.enums import AgentRunStatus, Evidence, OutsideSource, OutsideStatus
from app.models import AgentRun, OutsideDataResult, OutsideFinding, Submission

NAME = "managed-agents-web"
VERSION = "1"
KIND = "web"

FOUND = "found"
NOTHING_FOUND = "nothing_found"
NOT_REACHED = "not_reached"
OUTCOMES = (FOUND, NOTHING_FOUND, NOT_REACHED)


class Refused(ValueError):
    """An entry the run's record cannot bear out, in words for the agent."""


def is_web_finding(db: Session, finding: OutsideFinding) -> bool:
    result = db.get(OutsideDataResult, finding.result_id)
    return result is not None and result.source == OutsideSource.WEB


def current_result_ids(db: Session, submission_id: uuid.UUID) -> list[uuid.UUID]:
    """The web results of the runs whose findings are current: a run's stop being
    current only when a later run of the same agent finished."""
    runs = db.execute(
        select(AgentRun.agent, AgentRun.requested_at, AgentRun.status, AgentRun.web_result_id)
        .where(AgentRun.submission_id == submission_id)
        .order_by(AgentRun.requested_at)
    ).all()
    current = []
    for agent, at, _status, result_id in runs:
        if result_id is None:
            continue
        later_finished = any(
            other_agent == agent and other_at > at and other_status == AgentRunStatus.FINISHED
            for other_agent, other_at, other_status, _ in runs
        )
        if not later_finished:
            current.append(result_id)
    return current


def current_findings(db: Session, submission: Submission) -> list[OutsideFinding]:
    """The web findings of current runs, in the order recorded."""
    ids = current_result_ids(db, submission.id)
    if not ids:
        return []
    query = (
        select(OutsideFinding)
        .join(OutsideDataResult, OutsideDataResult.id == OutsideFinding.result_id)
        .where(
            OutsideFinding.organisation_id == submission.organisation_id,
            OutsideDataResult.submission_id == submission.id,
            OutsideDataResult.source == OutsideSource.WEB,
            OutsideFinding.result_id.in_(ids),
        )
        .order_by(OutsideFinding.id)
    )
    return list(db.scalars(query))


def ensure_result(db: Session, run: AgentRun, ledger: Ledger) -> OutsideDataResult:
    """The run's one web result, made when it first has something to hold."""
    if run.web_result_id is not None:
        result = db.get_one(OutsideDataResult, run.web_result_id)
    else:
        submission = db.get_one(Submission, run.submission_id)
        result = OutsideDataResult(
            organisation_id=run.organisation_id,
            submission_id=run.submission_id,
            insured_id=submission.insured_id,
            source=OutsideSource.WEB,
            connector=NAME,
            connector_version=VERSION,
            requested_by_user_id=run.requested_by_user_id,
            status=OutsideStatus.RETURNED,
            payload={"run_agent": str(run.agent), "answers": []},
            synthetic=False,
        )
        db.add(result)
        db.flush()
        run.web_result_id = result.id
    result.payload = {**(result.payload or {}), **ledger.web_record()}
    return result


def record(
    db: Session, run: AgentRun, ledger: Ledger, given: dict[str, Any]
) -> tuple[OutsideFinding | None, str]:
    """One entry of `record_web_finding`, checked. Returns the finding written (None for
    "nothing found" and "not reached") and words for the agent saying what checked."""
    outcome = str(given.get("outcome") or "")
    question = str(given.get("question") or "").strip()
    if outcome not in OUTCOMES:
        raise Refused(f"The outcome is one of {', '.join(OUTCOMES)}")
    if not question:
        raise Refused("Name the question searched on")
    at = datetime.now(UTC).isoformat()
    if outcome == NOTHING_FOUND:
        answered = [s for s in ledger.searches if not s.get("error")]
        if not answered:
            raise Refused(
                "Nothing found needs a search on this run's record that answered; "
                + ("none did" if ledger.searches else "none was made")
            )
        result = ensure_result(db, run, ledger)
        _answer(
            result,
            {
                "outcome": outcome,
                "question": question,
                "searched": [s["query"] for s in answered],
                "statement": _text(given.get("statement")),
                "at": at,
            },
        )
        return None, "Recorded: nothing found for this insured, on the searches this run made."
    if outcome == NOT_REACHED:
        url = str(given.get("url") or "").strip() or None
        failed = ledger.failed_reads_at(url)
        if not failed:
            raise Refused(
                "Not reached needs a page reading that failed on this run's record"
                + (f" at {url}" if url else "")
            )
        result = ensure_result(db, run, ledger)
        _answer(
            result,
            {
                "outcome": outcome,
                "question": question,
                "url": failed[-1]["url"],
                "error": failed[-1]["error"],
                "statement": _text(given.get("statement")),
                "at": at,
            },
        )
        return None, "Recorded: not reached."
    return _found(db, run, ledger, given, question)


def _text(value: Any) -> str | None:
    """What the agent wrote, as text, or None."""
    return (str(value).strip() or None) if value is not None else None


def _answer(result: OutsideDataResult, entry: dict[str, Any]) -> None:
    payload = dict(result.payload or {})
    payload["answers"] = [*payload.get("answers", []), entry]
    result.payload = payload


def _found(
    db: Session, run: AgentRun, ledger: Ledger, given: dict[str, Any], question: str
) -> tuple[OutsideFinding, str]:
    url = str(given.get("url") or "").strip()
    quote = str(given.get("quote") or "").strip()
    about = str(given.get("about") or "").strip() or None
    statement = str(given.get("statement") or "").strip()
    if not url or not quote or not statement:
        raise Refused("A web finding needs the page's address, the words quoted and one sentence")
    address = urlparse(url)
    if address.scheme not in ("http", "https") or not address.netloc or len(url) > 2000:
        raise Refused("The page's address must be an http or https address")
    read = ledger.pages_at(url)
    why = None
    if not long_enough(quote):
        evidence, why = Evidence.NOT_FOUND, "Too few words quoted to tell"
    elif not read:
        evidence, why = (
            Evidence.NOT_FOUND,
            "No page reading at this address returned text in this run",
        )
    elif any(quote_on_page(r["text"], quote) for r in read):
        evidence = Evidence.VERIFIED
    else:
        evidence, why = Evidence.NOT_FOUND, "The words are on no page this run read at this address"
    titles = ledger.titles_of(url)
    title = str(given.get("title") or "").strip() or None
    if not titles:
        title_on_record, title_checked = None, None  # a page read without a search
    else:
        title_on_record = titles[0]
        title_checked = bool(title) and any(
            (title or "").strip().lower() == t.strip().lower() for t in titles
        )
    result = ensure_result(db, run, ledger)
    finding = OutsideFinding(
        organisation_id=run.organisation_id,
        result_id=result.id,
        kind=KIND,
        summary=statement,
        details={
            "url": url,
            "title": title_on_record,
            "title_given": title,
            "title_checked": title_checked,
            "quote": quote,
            "evidence": str(evidence),
            **({"why": why} if why else {}),
            "question": question,
            "read_at": read[-1]["at"] if read else None,
            "run_id": str(run.id),
        },
        source_reference=url[:300],
        matched_name=(about or "")[:300] or None,
        matched_is_insured=bool(given.get("is_insured")),
    )
    db.add(finding)
    db.flush()
    words = (
        "Recorded; the words are on the page read."
        if evidence == Evidence.VERIFIED
        else (f"Recorded as source not found: {why}. It counts for nothing.")
    )
    if titles and not title_checked:
        words += f" The title is not the one the search gave ({title_on_record!r})."
    return finding, words
