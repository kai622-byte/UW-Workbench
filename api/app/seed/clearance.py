"""Seed step: clearance, run on the seeded book by clearance's own code.

Every extracted submission is cleared, in the order they were received and on the day
each arrived, exactly as the stage listener would have done it: an exact match is
recorded, a near match, a duplicate, a second wholesaler or a competing broker waits on a
person, the same insured's earlier submissions are linked, renewals are marked, a
submission too far from its effective date is held, and the named insureds are screened.
The generator plants repeat insureds, a duplicate, a competing broker, renewals of bound
history submissions, the two wholesale cases, a near match to the sanctions list, a
submission received too early and one whose clearance has since run out (generator 0.6.1).

Then, as a person would: the broker of record letters against the two planted renewals
are recorded by an underwriter from the documents on their files, as on letterhead and
signed (the third letter, on the competing broker's file, is left for a person). Last,
the daily jobs run for today: the window opens for what was too early, past clearances
lapse, and a letter past its rescission days takes effect, as of the dataset's day.
"""

from __future__ import annotations

from sqlalchemy import select

from app import clock
from app.clearance import engine, letters, window
from app.enums import Line, RoleKey, Stage
from app.models import Broker, Submission
from app.seed.context import SeedContext


def run(context: SeedContext) -> None:
    db = context.db
    organisation = context.organisation
    zone = clock.zone(db, organisation)
    for submission in db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == organisation.id,
            Submission.stage == Stage.EXTRACTED,
        )
        .order_by(Submission.received_at, Submission.id)
    ).all():
        engine.run(db, submission, today=submission.received_at.astimezone(zone).date())
    db.flush()
    _record_letters(context)
    # The synthetic world is as of the dataset's day: the jobs run for that day, and the
    # tick runs them for each day after.
    today = context.dataset.as_of
    window.open_windows(db, organisation, today)
    window.lapse_clearances(db, organisation, today)
    letters.make_effective(db, organisation, today)
    db.flush()


def _record_letters(context: SeedContext) -> None:
    db = context.db
    underwriter = context.holder(RoleKey.UNDERWRITER)
    for source in context.dataset.submissions:
        truth = source.letter
        if source.planted != "broker_of_record_letter" or truth is None:
            continue
        submission = db.get(Submission, source.id)
        if submission is None:
            continue
        found = letters.documents(db, submission)
        if not found:
            continue
        letters.record_letter(
            db,
            submission,
            underwriter,
            document=found[0],
            on_letterhead=True,
            signed=True,
            signed_by=truth.signed_by,
            signer_title=truth.signer_title,
            letter_date=truth.letter_date,
            received_on=None,
            lines=[Line(x) for x in truth.lines],
            from_broker=db.get(Broker, truth.from_broker_id),
            received_at=truth.received_at,
            today=context.dataset.as_of,
        )
    db.flush()
