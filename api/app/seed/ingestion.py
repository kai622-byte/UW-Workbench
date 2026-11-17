"""Seed step: a sender, and one generated submission in each line delivered through the
delivery route's own code (`app.ingestion.deliveries.receive`), as an outside product
would deliver them. They land in "extracted"; the later stage steps take them on.

The sender's key is not kept: the administrator issues a new one on the Ingestion page
to deliver more (`make deliver`).
"""

from __future__ import annotations

import json

from uw_synth.deliver import PRODUCT, deliveries

from app.enums import RoleKey
from app.ingestion import deliveries as ingestion
from app.ingestion import senders
from app.models import IngestionSender
from app.seed.context import SeedContext

SENDER_NAME = "Synthetic deliveries"


def run(context: SeedContext) -> None:
    db = context.db
    administrator = next(u for u in context.users.values() if RoleKey.ADMINISTRATOR in u.role_keys)
    created = senders.create(db, administrator, SENDER_NAME, PRODUCT)
    sender = db.get_one(IngestionSender, created.id)
    dataset = context.dataset
    for _, body in deliveries(dataset.seed, dataset.as_of, batch=0):
        ingestion.receive(db, sender, json.dumps(body).encode())
    db.flush()
