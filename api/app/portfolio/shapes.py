"""What the portfolio's filter bar offers, built from the records present."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.enums import Line, Stage
from app.models import Broker, BrokerOffice, IndustryType, Producer, Submission
from app.portfolio.schemas import OfficeOption, PortfolioFilterOptions, ProducerOption
from app.rules.industry import current_appetite_version
from app.schemas import BrokerSummary, IndustryOut, UserSummary


def filter_options(
    db: Session, organisation_id: uuid.UUID, underwriters: list[UserSummary]
) -> PortfolioFilterOptions:
    """What the filter bar offers, with the values present in the data. The underwriters
    are the work queue's."""
    org = organisation_id
    brokers = db.scalars(
        select(Broker).where(Broker.organisation_id == org).order_by(Broker.name)
    ).all()
    producers = db.scalars(
        select(Producer).where(Producer.organisation_id == org).order_by(Producer.name)
    ).all()
    offices = db.scalars(
        select(BrokerOffice).where(BrokerOffice.organisation_id == org).order_by(BrokerOffice.name)
    ).all()
    version = current_appetite_version(db, org)
    industries = (
        db.scalars(
            select(IndustryType)
            .where(IndustryType.version_id == version.id)
            .order_by(IndustryType.segment, IndustryType.name)
        ).all()
        if version
        else []
    )
    states: set[str] = set()
    for coverage in db.scalars(
        select(Submission.requested_coverage).where(Submission.organisation_id == org)
    ):
        for block in (coverage or {}).values():
            if isinstance(block, dict) and isinstance(block.get("governing_state"), str):
                states.add(block["governing_state"])
    return PortfolioFilterOptions(
        today=clock.today(db, org),
        underwriters=underwriters,
        brokers=[BrokerSummary.model_validate(b) for b in brokers],
        offices=[OfficeOption(id=o.id, name=o.name, broker_id=o.broker_id) for o in offices],
        producers=[ProducerOption(id=p.id, name=p.name, broker_id=p.broker_id) for p in producers],
        lines=list(Line),
        industry_types=[IndustryOut(key=i.key, name=i.name, segment=i.segment) for i in industries],
        segments=sorted({i.segment for i in industries}),
        states=sorted(s for s in states if s),
        stages=list(Stage),
    )
