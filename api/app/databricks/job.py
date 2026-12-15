"""A due brief and its receipt commit in one transaction. No other tick jobs run."""

from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import clock
from app.databricks.database import MAINTENANCE, engine, installed
from app.databricks.workspace import Workspace
from app.enums import TickStatus
from app.installation.base import Refused
from app.models import Organisation, TickRun, TickSettings
from app.tick.brief import write_briefs

BRIEFS = 582916345827


def run(ws: Workspace) -> str:
    if ws.principal != ws.target.job:
        raise Refused("Use the approved job principal.")
    with engine(ws, dedicated=True).begin() as sql:
        if not sql.scalar(
            text("SELECT pg_try_advisory_xact_lock_shared(:key)"), {"key": MAINTENANCE}
        ) or not sql.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": BRIEFS}):
            raise Refused("Another brief or maintenance session is active.")
        installed(sql, ws)
        with Session(sql) as db:
            org = db.get_one(Organisation, ws.target.organisation)
            settings = db.scalars(
                select(TickSettings).where(TickSettings.organisation_id == org.id)
            ).one()
            if settings.standing_and_follow_ups or not 0 <= settings.brief_hour <= 23:
                raise Refused("Only the daily brief is supported. Check the scheduled settings.")
            local = datetime.now(clock.zone(db, org))
            if local.hour < settings.brief_hour or db.scalar(
                select(TickRun.id).where(
                    TickRun.organisation_id == org.id, TickRun.as_of == local.date()
                )
            ):
                return "No brief due."
            counts = write_briefs(db, org, local.date())
            db.add(
                TickRun(
                    organisation_id=org.id,
                    as_of=local.date(),
                    status=TickStatus.DONE,
                    jobs={"write_briefs": counts},
                    finished_at=datetime.now(UTC),
                )
            )
            db.commit()
    return "Brief job recorded."
