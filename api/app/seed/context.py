"""What every seed step is given."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session
from uw_synth import Dataset

from app.enums import RoleKey
from app.models import Organisation, User


@dataclass
class SeedContext:
    db: Session
    organisation: Organisation
    users: dict[str, User]  # by full name
    dataset: Dataset

    def holder(self, key: RoleKey) -> User:
        """The first seeded user who holds the role: who a seed step acts as."""
        return next(u for u in self.users.values() if key in u.role_keys)
