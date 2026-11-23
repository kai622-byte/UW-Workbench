"""The agent's settings (depth contract section 17, A11 and A14; amendment point 7; lane
`m5l-agent`): the defaults where no row was written; a change under `config:edit`, logged
with who made it and from what to what; the same value changes and logs nothing; a cap
outside $0.10 to $25.00 is refused in words."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

import pytest
from app.agent import settings
from app.enums import RoleKey
from app.models import ActivityEvent, AgentSettings, User
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

Person = Callable[[RoleKey], User]
SignIn = Callable[[str], dict[str, str]]


def _logged(db: Session) -> list[ActivityEvent]:
    return list(
        db.scalars(
            select(ActivityEvent)
            .where(ActivityEvent.action == "agent.settings_changed")
            .order_by(ActivityEvent.occurred_at)
        )
    )


def test_the_defaults_stand_where_no_row_was_written(db: Session, person: Person) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    assert db.scalar(select(func.count()).select_from(AgentSettings)) == 0
    current = settings.read(db, owner.organisation_id)
    assert (current.run_cap, current.web_enabled) == (Decimal("3.00"), True)
    assert current.changed_by_user_id is None and current.changed_at is None


def test_a_change_is_logged_with_who_made_it_and_from_what_to_what(
    db: Session, person: Person
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    assert settings.change(db, owner, run_cap="5.50", web_enabled=False)
    current = settings.read(db, owner.organisation_id)
    assert (current.run_cap, current.web_enabled) == (Decimal("5.50"), False)
    assert current.changed_by_user_id == owner.id
    (entry,) = _logged(db)
    assert entry.actor_user_id == owner.id
    assert entry.summary == (
        "The underwriter agent's settings changed: the cap on a run: $3.00 to $5.50;"
        " the web search: on to off"
    )
    assert entry.details == {
        "before": {"run_cap": "3.00", "web_enabled": True},
        "after": {"run_cap": "5.50", "web_enabled": False},
    }


def test_the_same_value_changes_and_logs_nothing(db: Session, person: Person) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    assert not settings.change(db, owner, run_cap=Decimal("3"), web_enabled=True)
    assert db.scalar(select(func.count()).select_from(AgentSettings)) == 0  # not even the row
    assert settings.change(db, owner, web_enabled=False)
    assert not settings.change(db, owner, run_cap="3.00", web_enabled=False)
    assert len(_logged(db)) == 1
    # Only what changed is logged.
    assert settings.change(db, owner, run_cap="4.00", web_enabled=False)
    assert _logged(db)[-1].details == {"before": {"run_cap": "3.00"}, "after": {"run_cap": "4.00"}}


@pytest.mark.parametrize(
    ("cap", "said"),
    [
        ("0.09", "from $0.10 to $25.00; $0.09 is not"),
        ("25.01", "from $0.10 to $25.00; $25.01 is not"),
        ("0", "from $0.10 to $25.00"),
        ("-3", "from $0.10 to $25.00"),
        ("3.001", "dollars and cents"),
        ("three", "an amount in dollars"),
        ("NaN", "dollars and cents"),
    ],
)
def test_a_cap_outside_its_limits_is_refused_in_words(
    db: Session, person: Person, cap: str, said: str
) -> None:
    with pytest.raises(settings.Refused, match=said.replace("$", r"\$")):
        settings.change(db, person(RoleKey.CONFIGURATION_OWNER), run_cap=cap)
    assert _logged(db) == []


def test_the_limits_themselves_are_taken() -> None:
    assert settings.checked_cap("0.10") == Decimal("0.10")
    assert settings.checked_cap(25) == Decimal("25.00")


def test_the_routes_read_and_change_the_settings(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    owner = sign_in("margarethe")
    read = client.get("/api/agent/settings", headers=owner).json()
    assert read == {
        "run_cap": "3.00",
        "web_enabled": True,
        "run_cap_minimum": "0.10",
        "run_cap_maximum": "25.00",
        "run_cap_default": "3.00",
        "web_enabled_default": True,
        "changed_by": None,
        "changed_at": None,
        "can_edit": True,
    }
    changed = client.put("/api/agent/settings", headers=owner, json={"run_cap": "2.50"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["run_cap"] == "2.50"
    assert changed.json()["changed_by"]["name"] == "Margarethe Oyelaran"

    refused = client.put("/api/agent/settings", headers=owner, json={"run_cap": 40})
    assert refused.status_code == 422
    assert refused.json()["detail"] == "The cap on a run is from $0.10 to $25.00; $40.00 is not"

    approver = sign_in("silas")
    assert client.get("/api/agent/settings", headers=approver).json()["can_edit"] is False
    forbidden = client.put("/api/agent/settings", headers=approver, json={"web_enabled": False})
    assert forbidden.status_code == 403
    assert settings.read(db, db.scalars(select(User)).first().organisation_id).web_enabled  # type: ignore[union-attr]
