"""Seed the database: the carrier's own people, then a synthetic book of submissions.

    python -m app.seed                 # seed if the database is empty
    python -m app.seed --reset         # drop everything, migrate, seed again

The organisation and its people come first (`organisation.py`). Then each stage's
seed step runs in the order `STEPS` lists them; a lane adds its stage's step with one
line there. Everything is deterministic for a given seed and as-of date.
"""

from __future__ import annotations

from importlib import import_module
from pathlib import Path

from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_synth import Dataset

from app import listeners
from app.models import Organisation
from app.seed.context import SeedContext
from app.seed.organisation import EMAIL_DOMAIN, seed_organisation

STEPS = (
    "intake",  # the synthetic book, as received and read
    "history",  # the closed history, standing in for an outcome import
    "rules",  # the expected appetite rules, loaded and approved
    "ingestion",  # a sender, and a submission in each line delivered through its route
    "clearance",  # clearance run on the extracted book
    "triage",  # the profitability table, the first score settings, the book triaged
    "risk",  # workplace safety for the book in review, one waiting on the broker
    "property",  # hazard and crime grades for the property submissions in review
    "playbook",  # the expected playbook approved; the book in review read from recordings
    "agent",  # the underwriter agents' skill files approved; no run
    "handoff",  # the endorsement rules approved, recommendations, hand-offs, outcomes
    "brief",  # a second missing-information draft at one contact; the brief's jobs
    "portfolio",  # a few targets for the year, set by the CUO
    "summaries",  # the risk stage's summaries, from recordings, once the book stands
)


def seed(db: Session, dataset: Dataset) -> None:
    """Load the organisation, its users and `dataset` into an empty database."""
    organisation, users = seed_organisation(db)
    context = SeedContext(db, organisation, users, dataset)
    # Each step does its stage's work itself, so no listener runs after the seed commits
    # (contract section 3): otherwise every seeded fact would set the stages off again.
    with listeners.off():
        for name in STEPS:
            import_module(f"app.seed.{name}").run(context)


def is_seeded(db: Session) -> bool:
    return db.scalar(select(Organisation.id).limit(1)) is not None


def _alembic_config() -> Config:
    return Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))


__all__ = ["EMAIL_DOMAIN", "STEPS", "SeedContext", "is_seeded", "seed"]
