"""Seed step: risk analysis on the seeded book, by this lane's own code (contract
section 3; work order `m5d-risk`).

1. The synthetic factor table is loaded by the pricing actuary, as a person would load it
   (`app.risk.factors.load`), labelled synthetic. The class tables arrive with the book
   (`app.seed.intake`), before intake reads the classes against them.
2. Workplace safety history is requested for every submission in review, as an
   underwriter would on opening it. The source is the synthetic stand-in.
3. The summary is written for every submission in review from recorded responses only
   (`app.risk.summary.write_for_seed`); where none is recorded, none is written. The
   seed never calls a model.
4. One submission in review waits on the broker for its loss runs, by a date, so the
   queue's tab and the file's header have something to show; another has a draft of what
   is missing, written by code from its ask items, for a person to copy. Nothing is sent.

Nothing is written by hand: each record comes from the code a person's action runs.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app import clock
from app.enums import DraftTemplate, OutsideSource, RoleKey, Stage, WaitingParty
from app.models import Submission
from app.risk import drafts, factors, outside, summary, waiting
from app.seed.context import SeedContext

WAITING_REASON = "the loss runs for the last five years, by line of business"


def run(context: SeedContext) -> None:
    db, org = context.db, context.organisation
    underwriter = context.holder(RoleKey.UNDERWRITER)
    actuary = context.holder(RoleKey.PRICING_ACTUARY)
    rows = context.dataset.factor_rows
    if rows and factors.current(db, org.id) is None:
        factors.load(
            db,
            org.id,
            factors.csv_of(
                [
                    (r.line, r.kind, r.maturity_months, r.measure, r.factor, r.annual_rate)
                    for r in rows
                ]
            ),
            "factors.synthetic.csv",
            note="The synthetic factor table: invented, never a premium",
            synthetic=True,
            user=actuary,
        )
    in_review = db.scalars(
        select(Submission)
        .where(Submission.organisation_id == org.id, Submission.stage == Stage.IN_REVIEW)
        .order_by(Submission.reference)
    ).all()
    for submission in in_review:
        outside.request(db, submission, underwriter, OutsideSource.WORKPLACE_SAFETY)
    db.flush()
    for submission in in_review:
        summary.write_for_seed(db, submission)
    if in_review:
        waits = in_review[-1]
        due = clock.today(db, org.id) + timedelta(days=10)
        waiting.set_waiting_on(db, waits, underwriter, WaitingParty.BROKER, WAITING_REASON, due)
    for submission in in_review[:-1]:
        try:
            drafts.write(db, submission, DraftTemplate.MISSING_INFORMATION, underwriter)
        except drafts.Refused:
            continue  # nothing missing on this one: try the next
        break
    db.flush()
