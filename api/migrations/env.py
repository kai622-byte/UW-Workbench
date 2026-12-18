from typing import Any

from alembic import context
from app.config import get_settings
from app.models import Base
from sqlalchemy import Connection, create_engine

target_metadata = Base.metadata


def include_object(
    obj: Any, name: str | None, type_: str, reflected: bool, compare_to: Any
) -> bool:
    # PostGIS owns spatial_ref_sys; autogenerate must not try to drop it.
    return not (type_ == "table" and name == "spatial_ref_sys")


def run_migrations() -> None:
    if connection := context.config.attributes.get("connection"):
        migrate(connection)
        return
    url = context.config.attributes.get("database_url") or get_settings().database_url
    # The PostGIS image adds its geocoder schemas to the search path. Migrations only
    # ever concern the public schema.
    engine = create_engine(url, connect_args={"options": "-csearch_path=public"})
    with engine.connect() as connection:
        migrate(connection)


def migrate(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=include_object,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


run_migrations()
