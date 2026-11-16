"""What every seed step is given."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session
from uw_synth import Dataset

from app.models import Organisation, User


@dataclass
class SeedContext:
    db: Session
    organisation: Organisation
    users: dict[str, User]  # by full name
    dataset: Dataset
