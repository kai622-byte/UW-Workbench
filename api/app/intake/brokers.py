"""The list of brokers a person names an email's sender from, and adding one to it.

A broker is found for an email by its contacts' addresses and by its email domain
(`pipeline.match_sender`). An address of the organisation's own is never taken as a
broker's: a colleague who refers a broker's email on would otherwise make every
internal email match that broker.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import activity
from app.models import Broker, BrokerOffice, Producer, User
from app.schemas import AddBrokerRequest

_ADDRESS = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_STATE = re.compile(r"[A-Z]{2}")
_DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
_SHOWN_MAX = 60

# Mail services anyone can write from. A broker's contact may write from one, but such a
# domain is never a broker's: every sender there would be taken for that broker.
PUBLIC_MAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "msn.com",
        "yahoo.com",
        "icloud.com",
        "me.com",
        "aol.com",
        "proton.me",
        "protonmail.com",
    }
)


class Refused(Exception):
    """A broker that cannot be added as asked, with the status to answer and the words a
    person can act on."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


@dataclass(frozen=True)
class _Contact:
    name: str
    email: str
    phone: str | None


@dataclass(frozen=True)
class _Entered:
    """The request as it is stored: trimmed, the domain and address lower-cased, the
    state upper-cased."""

    name: str
    email_domain: str | None
    office_name: str
    city: str
    state: str
    contact: _Contact | None


def _required(value: str, what: str) -> str:
    value = value.strip()
    if not value:
        raise Refused(422, f"Give the {what}")
    return value


def _as_typed(value: str) -> str:
    return value if len(value) <= _SHOWN_MAX else value[: _SHOWN_MAX - 1] + "…"


def _checked_domain(typed: str | None) -> str | None:
    typed = (typed or "").strip()
    domain = typed.lower().removeprefix("@") or None
    if domain is None or _DOMAIN.fullmatch(domain):
        return domain
    shown = _as_typed(typed)
    after_at = domain.rpartition("@")[2]
    if "@" in domain and _DOMAIN.fullmatch(after_at):
        raise Refused(
            422,
            f'"{shown}" is an address, not a domain. The email domain is the part after the '
            f'"@": enter {after_at}, or leave the field empty.',
        )
    raise Refused(
        422,
        f'"{shown}" is not an email domain. Enter the part after the "@" in the broker\'s '
        "addresses, such as agency.example, or leave the field empty.",
    )


def _entered(request: AddBrokerRequest) -> _Entered:
    domain = _checked_domain(request.email_domain)
    state = request.office.state.strip().upper()
    if not _STATE.fullmatch(state):
        raise Refused(422, "Give the office's state as its two letters, such as OH")
    contact = None
    if request.contact is not None:
        address = request.contact.email.strip().lower()
        if not _ADDRESS.fullmatch(address):
            raise Refused(422, "Give the contact's email address, such as name@agency.example")
        contact = _Contact(
            name=_required(request.contact.name, "contact's name"),
            email=address,
            phone=(request.contact.phone or "").strip() or None,
        )
    return _Entered(
        name=_required(request.name, "broker's name"),
        email_domain=domain,
        office_name=_required(request.office.name, "office's name"),
        city=_required(request.office.city, "office's city"),
        state=state,
        contact=contact,
    )


def is_own_address(db: Session, organisation_id: uuid.UUID, address: str) -> bool:
    """Whether an email address, or a bare domain, is the organisation's own: it has the
    domain of one of the organisation's users (an address of a user has it too)."""
    domain = address.strip().lower().rpartition("@")[2]
    if not domain:
        return False
    return (
        db.scalar(
            select(User.id)
            .where(
                User.organisation_id == organisation_id,
                func.split_part(func.lower(User.email), "@", 2) == domain,
            )
            .limit(1)
        )
        is not None
    )


def list_brokers(db: Session, organisation_id: uuid.UUID) -> list[Broker]:
    """Every broker of the organisation, by name, with its offices."""
    return list(
        db.scalars(
            select(Broker)
            .where(Broker.organisation_id == organisation_id)
            .options(selectinload(Broker.offices))
            .order_by(func.lower(Broker.name), Broker.id)
        )
    )


def lock(db: Session, organisation_id: uuid.UUID) -> None:
    """The organisation's lock on its list of brokers, held to the end of the transaction,
    so two people adding the same broker at once cannot both pass the checks for a clash:
    nothing in the schema makes a broker's name, domain or contact unique."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"brokers:{organisation_id}"))))


def _name_key(name: str) -> str:
    """A broker's name as two are compared for a clash: letters and digits only, so
    "O'Neill Risk" and "ONeill Risk" are one name. `fields.match_key`, which the rest of
    intake compares names with, keeps a mark where the punctuation was."""
    return "".join(c for c in name.casefold() if c.isalnum())


def _domain_of(address: str) -> str:
    return address.rpartition("@")[2]


def _refuse_clashes(db: Session, organisation_id: uuid.UUID, entered: _Entered) -> None:
    """A broker is found for an email by its contacts' addresses, then by its domain
    (`pipeline.match_sender`), and a broker cannot be changed once added: anything that
    would take another broker's mail, or everyone's, is refused here."""
    domain = entered.email_domain
    contact = entered.contact
    if domain and is_own_address(db, organisation_id, domain):
        raise Refused(422, f"{domain} is the organisation's own email domain, not a broker's")
    if contact and is_own_address(db, organisation_id, contact.email):
        raise Refused(422, f"{contact.email} is the organisation's own address, not a broker's")
    if domain in PUBLIC_MAIL_DOMAINS:
        raise Refused(
            422,
            f"{domain} is a public mail service: leave the domain empty and give the "
            "contact's own address",
        )

    wanted = _name_key(entered.name)
    same_name = next(
        (
            b
            for b in db.scalars(
                select(Broker)
                .where(Broker.organisation_id == organisation_id)
                .order_by(Broker.name)
            )
            if _name_key(b.name) == wanted
        ),
        None,
    )
    if same_name is not None:
        raise Refused(409, f"{same_name.name} is already in the list of brokers")
    if domain:
        same_domain = db.scalar(
            select(Broker).where(
                Broker.organisation_id == organisation_id,
                func.lower(Broker.email_domain) == domain,
            )
        )
        if same_domain is not None:
            raise Refused(409, f"{domain} is already the email domain of {same_domain.name}")
        writes_here = db.scalars(
            select(Producer)
            .where(
                Producer.organisation_id == organisation_id,
                func.split_part(func.lower(Producer.email), "@", 2) == domain,
            )
            .order_by(Producer.email)
            .limit(1)
        ).first()
        if writes_here is not None:
            raise Refused(409, f"{domain} is where {writes_here.broker.name}'s contacts write from")
    if contact:
        same_contact = db.scalar(
            select(Producer).where(
                Producer.organisation_id == organisation_id,
                func.lower(Producer.email) == contact.email,
            )
        )
        if same_contact is not None:
            raise Refused(
                409, f"{contact.email} is already a contact of {same_contact.broker.name}"
            )
        owner = db.scalars(
            select(Broker)
            .where(
                Broker.organisation_id == organisation_id,
                func.lower(Broker.email_domain) == _domain_of(contact.email),
            )
            .order_by(Broker.name)
            .limit(1)
        ).first()
        if owner is not None:
            raise Refused(
                409,
                f"{contact.email} is at {owner.name}'s email domain: choose {owner.name} "
                "in the list",
            )


def add_broker(db: Session, user: User, request: AddBrokerRequest) -> Broker:
    """Add a broker, its office and, when given, its contact. Raises `Refused`."""
    organisation_id = user.organisation_id
    entered = _entered(request)
    lock(db, organisation_id)
    _refuse_clashes(db, organisation_id, entered)

    broker = Broker(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        name=entered.name,
        kind=request.kind,
        appointed=request.appointed,
        email_domain=entered.email_domain,
        # Only the office's city and state are asked for; the street is not known here.
        street="",
        city=entered.city,
        state=entered.state,
        postal_code="",
    )
    office = BrokerOffice(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        broker_id=broker.id,
        name=entered.office_name,
        city=entered.city,
        state=entered.state,
    )
    db.add_all([broker, office])
    db.flush()
    producer = None
    if entered.contact:
        producer = Producer(
            id=uuid.uuid4(),
            organisation_id=organisation_id,
            broker_id=broker.id,
            office_id=office.id,
            name=entered.contact.name,
            email=entered.contact.email,
            phone=entered.contact.phone,
        )
        db.add(producer)
        db.flush()

    activity.record(
        db,
        organisation_id=organisation_id,
        action="broker.added",
        subject_type="broker",
        subject_id=broker.id,
        user=user,
        summary=f"Added {broker.name} to the brokers, office {office.name} "
        f"({office.city}, {office.state})"
        + (f", contact {producer.name} <{producer.email}>" if producer else ""),
        details={
            "name": broker.name,
            "kind": broker.kind.value,
            "appointed": broker.appointed,
            "email_domain": broker.email_domain,
            "office": {
                "id": str(office.id),
                "name": office.name,
                "city": office.city,
                "state": office.state,
            },
            "contact": {
                "id": str(producer.id),
                "name": producer.name,
                "email": producer.email,
                "phone": producer.phone,
            }
            if producer
            else None,
        },
    )
    db.refresh(broker, ["offices"])
    return broker
