"""People named in an answer are looked up within the organisation, a set of ids at a time."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from app.enums import RoleKey
from app.models import Organisation, User
from app.people import names, summaries
from sqlalchemy import event
from sqlalchemy.orm import Session

Person = Callable[[RoleKey], User]


def _outsider(db: Session) -> User:
    other = Organisation(name="Elsewhere", slug=f"elsewhere-{uuid.uuid4().hex[:6]}")
    db.add(other)
    db.flush()
    outsider = User(
        organisation_id=other.id, email="outsider@elsewhere.example", name="Odile Outsider"
    )
    db.add(outsider)
    db.flush()
    return outsider


def test_only_the_organisations_people_come_back(db: Session, person: Person) -> None:
    underwriter, actuary = person(RoleKey.UNDERWRITER), person(RoleKey.PRICING_ACTUARY)
    assert underwriter.id != actuary.id
    assert underwriter.organisation_id == actuary.organisation_id
    outsider = _outsider(db)
    org = underwriter.organisation_id
    asked = [underwriter.id, actuary.id, outsider.id]

    assert names(db, asked, org) == {underwriter.id: underwriter.name, actuary.id: actuary.name}
    found = summaries(db, asked, org)
    assert set(found) == {underwriter.id, actuary.id}
    assert found[underwriter.id].name == underwriter.name


def test_a_person_of_another_organisation_is_left_out_even_when_asked_for(
    db: Session, person: Person
) -> None:
    ours = person(RoleKey.UNDERWRITER)
    outsider = _outsider(db)

    assert names(db, [outsider.id], ours.organisation_id) == {}
    assert summaries(db, [outsider.id], ours.organisation_id) == {}
    assert names(db, [outsider.id], outsider.organisation_id) == {outsider.id: outsider.name}


def test_none_and_nothing_give_nothing(db: Session, person: Person) -> None:
    ours = person(RoleKey.UNDERWRITER)
    org = ours.organisation_id
    statements: list[str] = []

    def _count(*args: object) -> None:
        statements.append(str(args[2]))

    bind = db.connection()
    event.listen(bind, "before_cursor_execute", _count)
    try:
        assert names(db, [], org) == {}
        assert summaries(db, [], org) == {}
        assert names(db, [None, None], org) == {}
        assert summaries(db, [None], org) == {}
    finally:
        event.remove(bind, "before_cursor_execute", _count)
    assert statements == []
    assert names(db, [None, ours.id], org) == {ours.id: ours.name}
