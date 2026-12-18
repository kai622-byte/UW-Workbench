"""python -m app.seed: migrate, then seed the database if it is empty."""

from __future__ import annotations

import argparse
from datetime import UTC, date, datetime
from pathlib import Path

from alembic import command
from sqlalchemy import Connection, select, text
from uw_synth import generate

from app import storage
from app.config import get_settings
from app.db import get_engine, get_sessionmaker
from app.models import Organisation
from app.seed import _alembic_config, is_seeded, seed
from app.seed.agent import add_if_missing as add_skill_files_if_missing
from app.seed.organisation import ORGANISATION, add_missing_people


def check_destination(sql: Connection) -> None:
    settings = get_settings()
    if settings.installed_org or settings.auth_mode != "dev":
        raise ValueError("Seeding requires the development installation")
    if sql.scalar(text("SELECT to_regclass('public.organisation') IS NOT NULL")):
        rows = sql.execute(select(Organisation.name, Organisation.slug)).all()
        if rows and rows != [ORGANISATION]:
            raise ValueError("Only the synthetic organisation may be seeded or reset")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the workbench database.")
    parser.add_argument("--seed", type=int, default=20261114)
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        default=None,
        help="'today' for the seeded book, YYYY-MM-DD. Defaults to the current date.",
    )
    parser.add_argument("--reset", action="store_true", help="drop all data first")
    parser.add_argument(
        "--ground-truth",
        type=Path,
        default=Path("synth/out/ground_truth.json"),
        help="where to save the generated dataset as JSON",
    )
    args = parser.parse_args()

    config = _alembic_config()
    with get_engine().begin() as sql:
        check_destination(sql)
        config.attributes["connection"] = sql
        if args.reset:
            config.attributes["reset_synthetic"] = True
            command.downgrade(config, "base")
        command.upgrade(config, "head")
    # The seed stores files (a planted loss run) before the API has started, and the API's
    # start is what creates the documents container: a fresh Azurite has none yet.
    storage.ensure_container()

    with get_sessionmaker()() as db:
        if is_seeded(db):
            added = add_missing_people(db)
            db.commit()
            skilled = add_skill_files_if_missing(db)
            db.commit()
            if skilled:
                print(f"Loaded and approved the agents' skill files for {', '.join(skilled)}.")
            if added:
                print(f"Added the people a later step brought: {', '.join(added)}.")
            print("Database already has data; not seeding. Use --reset to start again.")
            return
        dataset = generate(
            seed=args.seed, as_of=args.as_of or datetime.now(UTC).date(), count=args.count
        )
        seed(db, dataset)
        db.commit()

    args.ground_truth.parent.mkdir(parents=True, exist_ok=True)
    args.ground_truth.write_text(dataset.model_dump_json(indent=2) + "\n")
    print(
        f"Seeded {len(dataset.submissions)} submissions (seed {dataset.seed}, "
        f"as of {dataset.as_of}). Ground truth saved to {args.ground_truth}."
    )


if __name__ == "__main__":
    main()
