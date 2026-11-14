"""Tests run against a real PostgreSQL with PostGIS (see README for how to start one).

The schema is built once per run by the real migrations and seeded with the
standard 50 submissions. Each test then runs inside a transaction that is
rolled back, so tests cannot see each other's changes.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from datetime import date

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://workbench:workbench@localhost:5432/workbench_test"
)
os.environ["AZURE_STORAGE_CONNECTION_STRING"] = ""

import pytest
from alembic import command
from app.db import get_db, get_engine
from app.main import app
from app.seed import EMAIL_DOMAIN, _alembic_config, seed
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from uw_synth import Dataset, generate

AS_OF = date(2026, 11, 16)


@pytest.fixture(scope="session")
def dataset() -> Dataset:
    return generate(as_of=AS_OF, count=50)


@pytest.fixture(scope="session")
def engine(dataset: Dataset) -> Iterator[Engine]:
    config = _alembic_config()
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    engine = get_engine()
    with Session(engine) as session:
        seed(session, dataset)
        session.commit()
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    def override() -> Iterator[Session]:
        yield db
        db.flush()

    app.dependency_overrides[get_db] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def email(first_name: str) -> str:
    names = {
        "priya": "priya.venkataraman",
        "tobias": "tobias.ferreira",
        "halima": "halima.osei",
        "dexter": "dexter.lindgren",
        "constance": "constance.achterberg",
        "ignatius": "ignatius.bello",
        "rowan": "rowan.castellane",
    }
    return f"{names[first_name]}@{EMAIL_DOMAIN}"


@pytest.fixture
def sign_in(client: TestClient) -> Callable[[str], dict[str, str]]:
    """Sign in as a seeded user by first name; returns the Authorization header."""

    def _sign_in(first_name: str) -> dict[str, str]:
        response = client.post("/api/auth/dev-login", json={"email": email(first_name)})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _sign_in
