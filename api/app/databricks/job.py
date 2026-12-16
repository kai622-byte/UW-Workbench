"""A due brief and its receipt commit in one transaction. No other tick jobs run."""

from datetime import UTC, date, datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import clock
from app.databricks import custody
from app.databricks.database import MAINTENANCE, engine, installed
from app.databricks.workspace import Workspace
from app.enums import TickStatus
from app.installation.base import Refused
from app.models import Brief, Organisation, TickRun, TickSettings, User
from app.tick.brief import write_briefs

BRIEFS = 582916345827


def due(local: datetime, hour: int, latest: date | None) -> bool:
    if latest and latest > local.date():
        raise Refused("A scheduled receipt is ahead of the local day. Check the clock.")
    if latest and (local.date() - latest).days > 1:
        print('{"event":"missed_brief_day"}', flush=True)
    return latest != local.date() and local.hour >= hour


def run(ws: Workspace) -> str:
    if ws.principal != ws.target.job:
        raise Refused("Use the approved job principal.")
    with engine(ws, dedicated=True).begin() as sql:
        if not sql.scalar(
            text("SELECT pg_try_advisory_xact_lock_shared(:key)"), {"key": MAINTENANCE}
        ) or not sql.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": BRIEFS}):
            raise Refused("Another brief or maintenance session is active.")
        installed(sql, ws)
        custody.check(sql, ws, clean=True)
        with Session(sql) as db:
            org = db.get_one(Organisation, ws.target.organisation)
            settings = db.scalars(
                select(TickSettings).where(TickSettings.organisation_id == org.id)
            ).one()
            if settings.standing_and_follow_ups or not 0 <= settings.brief_hour <= 23:
                raise Refused("Only the daily brief is supported. Check the scheduled settings.")
            local = datetime.now(clock.zone(db, org))
            latest = db.scalar(
                select(func.max(TickRun.as_of)).where(TickRun.organisation_id == org.id)
            )
            scheduled = due(local, settings.brief_hour, latest)
            existing = db.scalars(
                select(TickRun).where(
                    TickRun.organisation_id == org.id, TickRun.as_of == local.date()
                )
            ).all()
            if existing:
                count = db.scalar(
                    select(func.count())
                    .select_from(Brief)
                    .where(Brief.organisation_id == org.id, Brief.for_date == local.date())
                )
                if (
                    len(existing) != 1
                    or existing[0].status != TickStatus.DONE
                    or existing[0].jobs.get("write_briefs", {}).get("briefs") != count
                ):
                    raise Refused("Reconcile inconsistent scheduled receipts.")
                return "No brief due."
            if not scheduled:
                return "No brief due."
            expected = (
                db.scalar(
                    select(func.count())
                    .select_from(User)
                    .where(User.organisation_id == org.id, User.is_active)
                )
                if local.weekday() < 5
                else 0
            )
            counts = write_briefs(db, org, local.date())
            if (
                counts.get("briefs") != expected
                or datetime.now(clock.zone(db, org)).date() != local.date()
            ):
                raise Refused("The scheduled day or recipient count changed.")
            db.add(
                TickRun(
                    organisation_id=org.id,
                    as_of=local.date(),
                    status=TickStatus.DONE,
                    jobs={"write_briefs": counts},
                    finished_at=datetime.now(UTC),
                )
            )
            custody.check(sql, ws, clean=True)
            db.commit()
    return "Brief job recorded."
