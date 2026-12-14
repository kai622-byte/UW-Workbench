"""Seed step: the carrier's own organisation, roles, people and authority limits."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import AuthorityKind, Line, RoleKey
from app.models import AuthorityLimit, Organisation, Role, TickSettings, User, UserRole

ORGANISATION = ("Quillfeather Insurance Company", "quillfeather")
EMAIL_DOMAIN = "quillfeather.example"

# Titles are data (contract C4): a role is known by its key; its name may change.
ROLES: list[tuple[RoleKey, str, str]] = [
    (RoleKey.UNDERWRITER, "Underwriter",
     "Works the ranked queue, reviews the risk, declines or hands off ready for rating"),
    (RoleKey.UNDERWRITING_ASSISTANT, "Underwriting assistant",
     "Resolves intake and clearance exceptions, chases missing information"),
    (RoleKey.UNDERWRITING_MANAGER, "Underwriting manager",
     "Assigns work, re-scores, sends on a submission that needs information"),
    (RoleKey.PRICING_ACTUARY, "Pricing actuary",
     "Reads the book, the profitability table and the outcomes"),
    (RoleKey.ADMINISTRATOR, "Administrator", "Users and connections"),
    (RoleKey.CONFIGURATION_OWNER, "Chief underwriting officer",
     "Owns the appetite guide, endorsement rules, score settings and targets; submits changes"),
    (RoleKey.CONFIGURATION_APPROVER, "Head of the profit centre",
     "Approves or returns the changes the configuration owner submits"),
    (RoleKey.TECHNICAL_LEAD, "Technical lead",
     "Builds and maintains the workbench; reads suggestions and feedback"),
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
    ("Margarethe Oyelaran", "Chief Underwriting Officer", RoleKey.CONFIGURATION_OWNER, None),
    ("Silas Thorvaldsen", "Head of the Profit Centre", RoleKey.CONFIGURATION_APPROVER, None),
    ("Wendeline Marchetti", "Technical Lead", RoleKey.TECHNICAL_LEAD, None),
]  # fmt: skip


def _email(name: str) -> str:
    return f"{name.lower().replace(' ', '.')}@{EMAIL_DOMAIN}"


# The first active person with each set of roles represents it in the demo.
DEMO_LOGIN_ORDER = {_email(name): index for index, (name, *_) in enumerate(USERS)}


def seed_organisation(db: Session) -> tuple[Organisation, dict[str, User]]:
    organisation = Organisation(name=ORGANISATION[0], slug=ORGANISATION[1])
    db.add(organisation)
    db.flush()
    roles = {
        key: Role(organisation_id=organisation.id, key=key, name=name, description=description)
        for key, name, description in ROLES
    }
    db.add_all(roles.values())
    db.add(TickSettings(organisation_id=organisation.id))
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


def add_missing_people(db: Session) -> list[str]:
    """On a database seeded before a role or person was added here (the technical lead,
    depth contract section 2), add the people that are missing, with their roles. The
    roles themselves come with their migrations. Returns the names added."""
    added: list[str] = []
    for organisation in db.scalars(select(Organisation)).all():
        roles = {
            r.key: r
            for r in db.scalars(select(Role).where(Role.organisation_id == organisation.id))
        }
        known = set(db.scalars(select(User.email).where(User.organisation_id == organisation.id)))
        for name, title, role, authority in USERS:
            # People with authority limits come only with a full seed, never topped up.
            if _email(name) in known or role not in roles or authority:
                continue
            user = User(organisation_id=organisation.id, email=_email(name), name=name, title=title)
            db.add(user)
            db.flush()
            db.add(
                UserRole(organisation_id=organisation.id, user_id=user.id, role_id=roles[role].id)
            )
            added.append(name)
    db.flush()
    return added
