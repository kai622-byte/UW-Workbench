"""Seed step: the carrier's own organisation, roles, people and authority limits."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app.enums import AuthorityKind, Line, RoleKey
from app.models import AuthorityLimit, Organisation, Role, User, UserRole

ORGANISATION = ("Quillfeather Insurance Company", "quillfeather")
EMAIL_DOMAIN = "quillfeather.example"

ROLES: list[tuple[RoleKey, str, str]] = [
    (RoleKey.UNDERWRITER, "Underwriter",
     "Works the ranked queue, reviews the risk, prices, quotes or declines"),
    (RoleKey.UNDERWRITING_ASSISTANT, "Underwriting assistant",
     "Resolves intake and clearance exceptions, chases missing information"),
    (RoleKey.UNDERWRITING_MANAGER, "Underwriting manager",
     "Approves referrals, sets appetite and portfolio targets, watches the book"),
    (RoleKey.PRICING_ACTUARY, "Pricing actuary",
     "Reviews rating results and rate adequacy, owns the mapping to the rating system"),
    (RoleKey.ADMINISTRATOR, "Administrator", "Users, authority limits, data connections"),
]  # fmt: skip

# (name, title, role, authority: max insured value, max liability limit, max premium)
USERS: list[tuple[str, str, RoleKey, tuple[int, int, int] | None]] = [
    ("Priya Venkataraman", "Senior Underwriter", RoleKey.UNDERWRITER,
     (15_000_000, 2_000_000, 250_000)),
    ("Tobias Ferreira", "Underwriter", RoleKey.UNDERWRITER, (7_500_000, 1_000_000, 100_000)),
    ("Halima Osei", "Underwriter", RoleKey.UNDERWRITER, (7_500_000, 1_000_000, 100_000)),
    ("Dexter Lindgren", "Underwriting Assistant", RoleKey.UNDERWRITING_ASSISTANT, None),
    ("Constance Achterberg", "Underwriting Manager", RoleKey.UNDERWRITING_MANAGER,
     (50_000_000, 5_000_000, 1_000_000)),
    ("Ignatius Bello", "Pricing Actuary", RoleKey.PRICING_ACTUARY, None),
    ("Rowan Castellane", "Administrator", RoleKey.ADMINISTRATOR, None),
]  # fmt: skip


def _email(name: str) -> str:
    return f"{name.lower().replace(' ', '.')}@{EMAIL_DOMAIN}"


def seed_organisation(db: Session) -> tuple[Organisation, dict[str, User]]:
    organisation = Organisation(name=ORGANISATION[0], slug=ORGANISATION[1])
    db.add(organisation)
    db.flush()
    roles = {
        key: Role(organisation_id=organisation.id, key=key, name=name, description=description)
        for key, name, description in ROLES
    }
    db.add_all(roles.values())
    db.flush()
    users: dict[str, User] = {}
    for name, title, role, authority in USERS:
        user = User(
            organisation_id=organisation.id,
            email=_email(name),
            name=name,
            title=title,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(organisation_id=organisation.id, user_id=user.id, role_id=roles[role].id))
        if authority:
            tiv, limit, premium = authority
            for line, kind, amount in [
                (Line.PROPERTY, AuthorityKind.MAX_TOTAL_INSURED_VALUE, tiv),
                (Line.PROPERTY, AuthorityKind.MAX_PREMIUM, premium),
                (Line.GENERAL_LIABILITY, AuthorityKind.MAX_LIABILITY_LIMIT, limit),
                (Line.GENERAL_LIABILITY, AuthorityKind.MAX_PREMIUM, premium),
            ]:
                db.add(
                    AuthorityLimit(
                        organisation_id=organisation.id,
                        user_id=user.id,
                        line=line,
                        kind=kind,
                        amount=Decimal(amount),
                    )
                )
        users[name] = user
    db.flush()
    for user in users.values():
        db.refresh(user)
    return organisation, users
