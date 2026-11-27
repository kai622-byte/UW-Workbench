"""Removing a broker from the list of brokers, for good.

Only a broker nothing rests on is removed: no record refers to it, to one of its offices
or to one of its contacts (`REFERENCES`), and no other broker's contact is at one of its
offices. Closed history counts, so a broker that ever had a submission stays. Removing
takes the broker, its offices and its contacts together.

What does not block removal: an email's reading may hold the id of the broker a person
named for it, and the pipeline treats a broker it cannot find as an unknown sender; a
saved view's filters may hold it and then match nothing; the activity log names it in
its entries, which stay as they are (the log is append-only).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, func, select, union_all
from sqlalchemy.orm import Session, selectinload

from app import activity
from app.intake import brokers as intake_brokers
from app.intake import deletion
from app.models import (
    AssignmentRule,
    Broker,
    BrokerOffice,
    BrokerOfRecordLetter,
    FollowUp,
    Producer,
    Submission,
    User,
)
from app.schemas import BrokerContactOut, BrokerOfficeOut, BrokerRemoved, ListedBroker

REASON_MAX = 2000
INTAKE_BUSY = "Intake is reading an email right now. Try again in a minute."


class Refused(Exception):
    """A broker that cannot be removed as asked, with the status to answer and the words
    a person can act on."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


@dataclass(frozen=True)
class Reference:
    """A kind of record that refers to a broker, one of its offices or one of its
    contacts, through the columns named. A record counts once however many of its
    columns refer to the same broker. `of_another_broker` is for a record that belongs
    to a broker itself (a contact): it counts only when that broker is another, since a
    broker's own contacts go with it."""

    model: Any
    columns: tuple[str, ...]
    one: str
    many: str
    of_another_broker: bool = False

    def words(self, count: int) -> str:
        return f"{count} {self.one if count == 1 else self.many}"


# Every foreign key to `broker`, `broker_office` and `producer` outside the broker's own
# offices and contacts; `test_brokers_remove.py` fails when the models gain one not here.
REFERENCES: tuple[Reference, ...] = (
    Reference(
        Submission,
        ("broker_id", "retail_broker_id", "office_id", "producer_id"),
        "submission",
        "submissions",
    ),
    Reference(
        BrokerOfRecordLetter,
        ("from_broker_id", "to_broker_id"),
        "broker of record letter",
        "broker of record letters",
    ),
    Reference(FollowUp, ("broker_id", "office_id", "producer_id"), "follow-up", "follow-ups"),
    Reference(AssignmentRule, ("broker_id",), "assignment rule", "assignment rules"),
    Reference(
        Producer,
        ("office_id",),
        "contact of another broker at its offices",
        "contacts of another broker at its offices",
        of_another_broker=True,
    ),
)

# The foreign keys of what goes with the broker.
REMOVED_WITH_IT: frozenset[tuple[str, str]] = frozenset(
    {("broker_office", "broker_id"), ("producer", "broker_id"), ("producer", "office_id")}
)


def _pairs(reference: Reference, organisation_id: uuid.UUID) -> list[Select[Any]]:
    """(record id, broker id) for each column of `reference`, the broker found through
    the office or contact the column points at."""
    model = reference.model
    selects: list[Select[Any]] = []
    for name in reference.columns:
        column = getattr(model, name)
        (key,) = model.__table__.c[name].foreign_keys
        target = key.column.table.name
        if target == "broker":
            pair = select(model.id.label("record_id"), column.label("broker_id")).where(
                column.is_not(None)
            )
        elif target == "broker_office":
            pair = select(model.id.label("record_id"), BrokerOffice.broker_id).join(
                BrokerOffice, BrokerOffice.id == column
            )
            if reference.of_another_broker:
                pair = pair.where(model.broker_id != BrokerOffice.broker_id)
        elif target == "producer":
            pair = select(model.id.label("record_id"), Producer.broker_id).join(
                Producer, Producer.id == column
            )
        else:
            raise ValueError(f"{model.__tablename__}.{name} refers to {target}, not a broker")
        if reference.of_another_broker and target != "broker_office":
            raise ValueError(f"{model.__tablename__}.{name}: another broker's is read by office")
        selects.append(pair.where(model.organisation_id == organisation_id))
    return selects


def reference_counts(
    db: Session, organisation_id: uuid.UUID, broker_ids: list[uuid.UUID] | None = None
) -> dict[uuid.UUID, dict[Reference, int]]:
    """How many records of each kind refer to each broker: one grouped query per kind."""
    counts: dict[uuid.UUID, dict[Reference, int]] = defaultdict(dict)
    for reference in REFERENCES:
        pairs = union_all(*_pairs(reference, organisation_id)).subquery()
        query = select(pairs.c.broker_id, func.count(pairs.c.record_id.distinct())).group_by(
            pairs.c.broker_id
        )
        if broker_ids is not None:
            query = query.where(pairs.c.broker_id.in_(broker_ids))
        for broker_id, count in db.execute(query):
            counts[broker_id][reference] = count
    return counts


def refusal(name: str, counts: dict[Reference, int]) -> str | None:
    """Why the broker cannot be removed, or None when it can."""
    found = [r.words(counts[r]) for r in REFERENCES if counts.get(r)]
    if not found:
        return None
    listed = found[0] if len(found) == 1 else f"{', '.join(found[:-1])} and {found[-1]}"
    return f"{name} has {listed}; it cannot be removed"


def list_brokers(db: Session, organisation_id: uuid.UUID) -> list[ListedBroker]:
    """Every broker of the organisation by name, with its offices and contacts, and
    whether it can be removed."""
    brokers = db.scalars(
        select(Broker)
        .where(Broker.organisation_id == organisation_id)
        .options(selectinload(Broker.offices), selectinload(Broker.producers))
        .order_by(func.lower(Broker.name), Broker.id)
    ).all()
    counts = reference_counts(db, organisation_id)
    listed = []
    for broker in brokers:
        why = refusal(broker.name, counts.get(broker.id, {}))
        listed.append(
            ListedBroker(
                id=broker.id,
                name=broker.name,
                kind=broker.kind,
                appointed=broker.appointed,
                email_domain=broker.email_domain,
                offices=[BrokerOfficeOut.model_validate(o) for o in broker.offices],
                contacts=[
                    BrokerContactOut.model_validate(p)
                    for p in sorted(broker.producers, key=lambda p: (p.name.lower(), p.email))
                ],
                added_at=broker.created_at,
                removable=why is None,
                refusal=why,
            )
        )
    return listed


def _reason(reason: str | None) -> str:
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise Refused(422, "Give the reason for removing the broker, in at least 3 characters")
    if len(reason) > REASON_MAX:
        raise Refused(422, f"Keep the reason to {REASON_MAX} characters")
    return reason


def remove_broker(
    db: Session, user: User, broker_id: uuid.UUID, reason: str | None
) -> BrokerRemoved:
    """Remove a broker nothing refers to, with its offices and contacts. Raises `Refused`.

    The organisation's intake lock is taken without waiting, so intake cannot open a
    submission for the broker meanwhile, and its brokers lock, so no one adds the same
    broker meanwhile. The broker's rows are locked too: a record that refers to one of
    them, written by anything else, waits for this transaction and then fails, rather
    than being written after the check."""
    organisation_id = user.organisation_id
    given = _reason(reason)
    if not deletion.try_lock(db, organisation_id):
        raise Refused(409, INTAKE_BUSY)
    intake_brokers.lock(db, organisation_id)
    broker = db.scalar(
        select(Broker)
        .where(Broker.id == broker_id, Broker.organisation_id == organisation_id)
        .with_for_update()
    )
    if broker is None:
        raise Refused(404, "Broker not found")
    offices = db.scalars(
        select(BrokerOffice).where(BrokerOffice.broker_id == broker.id).with_for_update()
    ).all()
    contacts = db.scalars(
        select(Producer).where(Producer.broker_id == broker.id).with_for_update()
    ).all()

    why = refusal(
        broker.name, reference_counts(db, organisation_id, [broker.id]).get(broker.id, {})
    )
    if why is not None:
        raise Refused(409, why)

    removed = BrokerRemoved(
        id=broker.id,
        name=broker.name,
        offices_removed=len(offices),
        contacts_removed=len(contacts),
    )
    for group in (contacts, offices, [broker]):
        for record in group:
            db.delete(record)
        db.flush()
    # Names no contact: who wrote from the broker goes with it.
    activity.record(
        db,
        organisation_id=organisation_id,
        action="broker.removed",
        subject_type="broker",
        subject_id=removed.id,
        user=user,
        summary=f"Removed {removed.name} from the brokers, with "
        f"{_count(removed.offices_removed, 'office')} and "
        f"{_count(removed.contacts_removed, 'contact')}",
        details={
            "name": removed.name,
            "reason": given,
            "offices_removed": removed.offices_removed,
            "contacts_removed": removed.contacts_removed,
        },
    )
    return removed


def _count(n: int, word: str) -> str:
    return f"{n} {word if n == 1 else word + 's'}"
