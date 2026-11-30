"""Unattended work (depth contract section 7): the tick, once a day and after `clock:set`.

`run` runs each job in `JOBS` for one organisation and day, each in its own transaction,
and records a `tick_run`. A job that fails is recorded and does not stop the others.
Every job is safe to run again for the same day. A lane adds its job with one line in
`JOBS`, as "module:function", called as function(db, organisation, as_of) and returning
counts of what it did.

Unattended work has two outputs, the submission file and each person's brief. It never
declines, moves a stage, confirms a fact, sends anything, or changes a point or a weight.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from importlib import import_module
from typing import Any

from sqlalchemy.orm import Session

from app.enums import TickStatus
from app.models import Organisation, TickRun

log = logging.getLogger(__name__)

JOBS: tuple[str, ...] = (
    "app.guide.spotting:read_changed",  # read again for the playbook where documents changed
    "app.clearance.window:open_windows",  # clear what was too early, from its day
    "app.clearance.window:lapse_clearances",  # lapse clearances past cleared_until
    "app.clearance.letters:make_effective",  # letters past their rescission days
    "app.outside.sanctions:keep_lists",  # OFAC's lists, once a day while the setting is on
    "app.clearance.sanctions:screen_unscreened",  # files due OFAC screening, or due it again
    "app.tick.brief:write_briefs",  # each person's brief for the day
    "app.clearance.brief:add_to_briefs",  # clearance's items in today's briefs
    "app.triage.memo:refresh_stale",  # scores whose values changed, under their versions
    "app.triage.memo:weekly_job",  # the weekly replay and calibration memo
    "app.followups.job:follow_up_job",  # a follow-up per underwriter and contact
    "app.risk.summary:rewrite_stale",  # summaries a changed value made stale, written again
    "app.handoff.no_outcome:no_outcome_job",  # quotes with no outcome, in the brief
    "app.tick.standing:standing_job",  # where the files stand, the last
)

Job = Callable[[Session, Organisation, date], dict[str, Any]]


def _job(target: str) -> Job:
    module, name = target.split(":")
    job: Job = getattr(import_module(module), name)
    return job


def run(db: Session, organisation: Organisation, as_of: date) -> TickRun:
    """Run every job for `organisation` on `as_of`. Commits after each job."""
    tick = TickRun(
        organisation_id=organisation.id,
        as_of=as_of,
        started_at=datetime.now(UTC),
        status=TickStatus.RUNNING,
        jobs={},
    )
    db.add(tick)
    db.commit()
    results: dict[str, Any] = {}
    failed = False
    for target in JOBS:
        name = target.split(":")[1]
        try:
            results[name] = _job(target)(db, organisation, as_of)
            db.commit()
        except Exception as exc:
            db.rollback()
            failed = True
            log.exception("tick job %s failed for %s on %s", name, organisation.slug, as_of)
            results[name] = {"error": f"{type(exc).__name__}: {exc}"[:500]}
    tick.jobs = results
    tick.status = TickStatus.FAILED if failed else TickStatus.DONE
    tick.finished_at = datetime.now(UTC)
    db.commit()
    return tick
