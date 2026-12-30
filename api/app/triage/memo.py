"""Triage's unattended work (depth contract section 7), one line each in `app.tick.JOBS`.

- `refresh_stale`: daily, a scored submission whose values changed since its score was
  worked out (a fact changed while nothing listened) is scored again under the versions
  it was triaged under.
- `weekly`: once a week, the appetite replay of the current versions over the open book,
  and the calibration memo: how tiers and the likelihood to bind level compared with recorded
  outcomes on the closed history, every figure with its counts.

Both are written by code. Neither changes a point or a weight, moves a stage or declines
anything. Each adds one line to the brief of the people who keep the configuration.
"""

from __future__ import annotations

import logging
import threading
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.permissions import Permission, has_permission
from app.enums import ConfigKind, DecisionKind, OutcomeSource, ReplayScope
from app.models import (
    Brief,
    CalibrationMemo,
    DecisionBasis,
    Fact,
    Organisation,
    Outcome,
    ReplayResult,
    ReplayRun,
    Submission,
    User,
)
from app.rules.loader import current_version
from app.triage import replay, run, tiers
from app.triage.score import current_score

log = logging.getLogger(__name__)

LEVEL_WORDS = {
    "low": "Low",
    "below_average": "Below average",
    "average": "Average",
    "above_average": "Above average",
    "high": "High",
    None: "Not enough history",
}
TIER_WORDS = tiers.WORDS


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _tell_the_configuration_owners(
    db: Session, organisation: Organisation, as_of: date, kind: str, text: str
) -> None:
    """Add a line to the day's brief of each person who keeps the configuration; the tick
    writes the briefs first, and a line already there is not added again."""
    people = db.scalars(
        select(User).where(User.organisation_id == organisation.id, User.is_active)
    ).all()
    for person in people:
        if not has_permission(person.role_keys, Permission.CONFIG_EDIT):
            continue
        brief = db.scalar(select(Brief).where(Brief.user_id == person.id, Brief.for_date == as_of))
        if brief is None:
            continue  # no brief that day (a weekend): the memo waits on its panel
        if any(item.get("kind") == kind for item in brief.items or []):
            continue
        brief.items = [*(brief.items or []), {"kind": kind, "text": text, "source": "triage"}]
    db.flush()


# -- daily -----------------------------------------------------------------------------


def _stale(db: Session, submission: Submission) -> bool:
    """Whether a value the current score rested on has changed since."""
    score = current_score(db, submission)
    if score:
        kept = (
            run._version(db, submission.organisation_id, score.playbook_version_id)
            if score.playbook_version_id
            else None
        )
        if run.read_since(db, submission, kept):
            return True
    basis = db.scalar(
        select(DecisionBasis).where(
            DecisionBasis.organisation_id == submission.organisation_id,
            DecisionBasis.submission_id == submission.id,
            DecisionBasis.decision == DecisionKind.TRIAGE,
            DecisionBasis.current.is_(True),
        )
    )
    if basis is None:
        return False
    now = {
        (f.subject_type, str(f.subject_id), f.field): f.value
        for f in db.scalars(
            select(Fact).where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
            )
        )
    }
    return any(
        now.get((r["subject_type"], r["subject_id"], r["field"])) != r["value"] for r in basis.facts
    )


def refresh_stale(db: Session, organisation: Organisation, as_of: date) -> dict[str, Any]:
    """Score again, under the versions triaged under, each scored submission whose values
    changed since its score. Safe to run again: a fresh score is no longer stale. Not on
    a Saturday or Sunday, which have no brief to say so in (DP16): Monday's tick does it."""
    if as_of.weekday() >= 5:
        return {"refreshed": 0, "not_a_working_day": 1}
    refreshed = 0
    for submission in db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == organisation.id,
            Submission.stage.in_(run.SCORED_STAGES),
        )
        .order_by(Submission.reference)
    ):
        if _stale(db, submission) and run.rerun_kept(db, submission) is not None:
            refreshed += 1
    if refreshed:
        _tell_the_configuration_owners(
            db,
            organisation,
            as_of,
            "scores_refreshed",
            f"{refreshed} score{'' if refreshed == 1 else 's'} worked out again after a value "
            "changed, under the versions each was triaged under",
        )
    return {"refreshed": refreshed}


# -- weekly ----------------------------------------------------------------------------


def _ratio(bound: int, quoted: int) -> str | None:
    if not quoted:
        return None
    return str((Decimal(bound) / Decimal(quoted)).quantize(Decimal("0.0001"), ROUND_HALF_UP))


def _order(words: dict[Any, str], key: Any) -> int:
    return list(words).index(key) if key in words else len(words)


def sections(db: Session, closed: ReplayRun) -> list[dict[str, Any]]:
    """The memo's figures, from a replay of the current versions over the closed history:
    for each tier and each likelihood to bind level, quotes and binds, with the submissions."""
    rows = db.scalars(
        select(ReplayResult).where(
            ReplayResult.run_id == closed.id,
            ReplayResult.organisation_id == closed.organisation_id,
        )
    ).all()
    quoted = [r for r in rows if r.factors.get("outcome") in ("bound", "quoted, not bound")]

    def table(key: Any, words: dict[Any, str]) -> list[dict[str, Any]]:
        cells: dict[Any, dict[str, Any]] = {}
        for r in quoted:
            k = key(r)
            cell = cells.setdefault(k, {"quoted": 0, "bound": 0, "submissions": []})
            cell["quoted"] += 1
            cell["bound"] += r.factors.get("outcome") == "bound"
            cell["submissions"].append(str(r.submission_id))
        return [
            {
                "label": words.get(k, str(k)),
                "key": k,
                "quoted": c["quoted"],
                "bound": c["bound"],
                "ratio": _ratio(c["bound"], c["quoted"]),
                "submissions": c["submissions"],
            }
            for k, c in sorted(cells.items(), key=lambda kv: _order(words, kv[0]))
        ]

    bound = sum(r.factors.get("outcome") == "bound" for r in quoted)
    # How many of the quotes stand in for an outcome import (labelled synthetic on screen).
    synthetic = (
        int(
            db.scalar(
                select(func.count(func.distinct(Outcome.submission_id))).where(
                    Outcome.organisation_id == closed.organisation_id,
                    Outcome.submission_id.in_([r.submission_id for r in quoted]),
                    Outcome.source == OutcomeSource.SYNTHETIC_HISTORY,
                )
            )
            or 0
        )
        if quoted
        else 0
    )
    return [
        {
            "key": "book",
            "title": "The closed history",
            "rows": [
                {
                    "label": "Quoted",
                    "key": "all",
                    "quoted": len(quoted),
                    "bound": bound,
                    "ratio": _ratio(bound, len(quoted)),
                    "submissions": [],
                    "synthetic": synthetic,
                }
            ],
        },
        {
            "key": "tier",
            "title": "Bound of quoted, by the tier the current versions give",
            "rows": table(lambda r: str(r.tier), TIER_WORDS),
        },
        {
            "key": "likelihood_to_bind",
            "title": "Bound of quoted, by the likelihood to bind the current versions give",
            "rows": table(lambda r: r.factors.get("level"), LEVEL_WORDS),
        },
    ]


def weekly(db: Session, organisation: Organisation, as_of: date) -> dict[str, Any]:
    """Once a week (the first tick of the week): the replay of the current appetite rules
    over the open book, and the calibration memo. Safe to run again in the same week."""
    week = _monday(as_of)
    if db.scalar(
        select(CalibrationMemo).where(
            CalibrationMemo.organisation_id == organisation.id, CalibrationMemo.for_week == week
        )
    ):
        return {"memo": 0, "replays": 0}
    appetite = current_version(db, organisation.id, ConfigKind.APPETITE_RULES)
    if appetite is None:
        return {"memo": 0, "replays": 0, "no_appetite_rules": 1}
    try:
        open_book = replay.execute(
            db,
            replay.start(
                db,
                None,
                organisation.id,
                {ConfigKind.APPETITE_RULES.value: str(appetite.id)},
                ReplayScope.OPEN_BOOK,
            ),
        )
        closed = replay.execute(
            db,
            replay.start(
                db,
                None,
                organisation.id,
                {ConfigKind.APPETITE_RULES.value: str(appetite.id)},
                ReplayScope.CLOSED_HISTORY,
                quoted_only=True,  # the memo reads quoted submissions only
            ),
        )
    except replay.Refused:
        return {"memo": 0, "replays": 0, "not_ready": 1}
    memo = CalibrationMemo(
        organisation_id=organisation.id,
        for_week=week,
        sections=[
            *sections(db, closed),
            {
                "key": "replays",
                "title": "The replays behind it",
                "open_book_replay_id": str(open_book.id),
                "closed_history_replay_id": str(closed.id),
                "rows": [],
            },
        ],
        written_at=datetime.now(UTC),
    )
    db.add(memo)
    db.flush()
    _tell_the_configuration_owners(
        db,
        organisation,
        as_of,
        "calibration_memo",
        f"The calibration memo for the week of {week.isoformat()} is written, with the "
        f"weekly replay over the open book ({open_book.counts.get('submissions', 0)} "
        "submissions). It changes no point and no weight.",
    )
    return {"memo": 1, "replays": 2}


def weekly_job(db: Session, organisation: Organisation, as_of: date) -> dict[str, Any]:
    """The tick's weekly job (one line in `JOBS`). The replays take seconds, and the tick
    also runs inside the request that moves "today" forward, so the work runs on its own
    session in a thread of its own, and the answer does not wait for it. A caller whose
    session holds its own connection (a transaction it decides on) gets it done inside
    that transaction instead. Safe to run again: a week with a memo does nothing."""
    if db.scalar(
        select(CalibrationMemo.id).where(
            CalibrationMemo.organisation_id == organisation.id,
            CalibrationMemo.for_week == _monday(as_of),
        )
    ):
        return {"memo": 0, "replays": 0}
    if not isinstance(db.get_bind(), Engine):
        return weekly(db, organisation, as_of)
    # Not a daemon: the tick command waits for it before it exits.
    threading.Thread(
        target=_weekly_in_new_session, args=(organisation.id, as_of), daemon=False
    ).start()
    return {"started": 1}


def _weekly_in_new_session(organisation_id: uuid.UUID, as_of: date) -> None:
    from app.db import get_sessionmaker

    with get_sessionmaker()() as db:
        try:
            organisation = db.get(Organisation, organisation_id)
            if organisation is not None:
                weekly(db, organisation, as_of)
                db.commit()
        except IntegrityError:
            db.rollback()  # another run wrote this week's memo first
        except Exception:
            log.exception("the weekly replay and calibration memo failed for %s", as_of)
            db.rollback()


def latest_memo(db: Session, organisation_id: uuid.UUID) -> CalibrationMemo | None:
    found: CalibrationMemo | None = db.scalar(
        select(CalibrationMemo)
        .where(CalibrationMemo.organisation_id == organisation_id)
        .order_by(CalibrationMemo.for_week.desc())
        .limit(1)
    )
    return found
