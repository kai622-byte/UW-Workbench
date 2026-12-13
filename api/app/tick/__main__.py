"""Run the scheduled work: `python -m app.tick` (`make tick`).

With `--if-due` (the review link's hourly job), each organisation's tick runs only once
its brief hour has come in its own time zone and no tick has succeeded today, so
the brief is written once a day at `brief_hour` whatever the season. Without it, the
tick runs now for each organisation's today.
"""

from __future__ import annotations

import argparse
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select

from app import clock, tick
from app.config import get_settings
from app.db import get_sessionmaker
from app.enums import TickStatus
from app.models import Organisation, TickRun, TickSettings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--if-due", action="store_true", help="only when the brief hour has come")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    if args.if_due and not get_settings().tick_on_schedule:
        logging.info("TICK_ON_SCHEDULE is off: nothing to do")
        return
    failed = False
    with get_sessionmaker()() as db:
        for organisation in db.scalars(select(Organisation)).all():
            today = clock.today(db, organisation)
            if args.if_due:
                hour = db.scalar(
                    select(TickSettings.brief_hour).where(
                        TickSettings.organisation_id == organisation.id
                    )
                )
                local = datetime.now(clock.zone(db, organisation))
                if local.hour < (hour if hour is not None else 6):
                    continue
                # Serialize the check with the commit of the running row. An interrupted
                # Azure job cannot still be running past its 30 minute replica timeout.
                db.execute(
                    select(Organisation.id)
                    .where(Organisation.id == organisation.id)
                    .with_for_update()
                )
                done = db.scalar(
                    select(TickRun.id).where(
                        TickRun.organisation_id == organisation.id,
                        TickRun.as_of == today,
                        or_(
                            TickRun.status == TickStatus.DONE,
                            and_(
                                TickRun.status == TickStatus.RUNNING,
                                TickRun.started_at >= datetime.now(UTC) - timedelta(minutes=30),
                            ),
                        ),
                    )
                )
                if done is not None:
                    db.commit()
                    continue
            run = tick.run(db, organisation, today)
            failed |= run.status == TickStatus.FAILED
            logging.info("tick for %s on %s: %s %s", organisation.slug, today, run.status, run.jobs)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
