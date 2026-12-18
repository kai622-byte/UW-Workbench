from uuid import UUID

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import ROOT, get_settings
from app.installation.base import Refused
from app.models import Base, Organisation, Role, User, UserRole


def add_account(db: Session, role: Role, email: str, subject: str) -> User:
    user = User(
        organisation_id=role.organisation_id,
        email=email,
        name=email[:200],
        external_subject=subject,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(organisation_id=role.organisation_id, user_id=user.id, role_id=role.id))
    return user


def schema_state(sql: Connection, organisation: UUID, config: Config) -> str | None:
    # Ignore PostGIS's own relations, never an unrelated customer table.
    tables = set(
        sql.scalars(
            text("""
        SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE c.relkind IN ('r','p','v','m','f','S') AND n.nspname NOT LIKE 'pg_%'
          AND n.nspname <> 'information_schema'
          AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass
                          AND d.objid=c.oid AND d.deptype='e')
    """)
        )
    )
    if not tables:
        return None
    if not {"organisation", "alembic_version"} <= tables:
        raise Refused("Use a dedicated empty database or this installation's database.")
    if list(sql.scalars(select(Organisation.id))) != [organisation]:
        raise Refused("The records belong to another installation.")
    revision = sql.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
    scripts = ScriptDirectory.from_config(config)
    if revision not in {r.revision for r in scripts.walk_revisions()}:
        raise Refused("Unknown database revision. Check the version and paired backup.")
    # A brief principal sees only an aggregate of the protected records.
    if get_settings().auth_mode == "databricks" and sql.scalar(
        text("SELECT relkind='v' FROM pg_class WHERE oid=to_regclass('public.uw_custody')")
    ):
        tables.discard("uw_custody")
    if revision == scripts.get_current_head() and tables != set(Base.metadata.tables) | {
        "alembic_version"
    }:
        raise Refused("The database tables do not match the installed version.")
    return str(revision)


def config_for_release() -> Config:
    return Config(str(ROOT / "api" / "alembic.ini"))


def web_app() -> FastAPI:
    from app.main import app

    mode = get_settings().auth_mode
    if mode == "rehearsal":
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    from starlette.middleware.base import RequestResponseEndpoint
    from starlette.requests import Request
    from starlette.responses import Response

    @app.middleware("http")
    async def protect(request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    assets = ROOT / "web"
    html = (assets / "index.html").read_text()
    if '<html lang="en">' not in html:
        raise Refused("Wrong web assets. Check the release.")
    page = html.replace('<html lang="en">', f'<html lang="en" data-workbench="{mode}">')
    app.mount("/assets", StaticFiles(directory=assets / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    def index(path: str) -> HTMLResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404)
        return HTMLResponse(
            page,
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'none'; "
                "object-src 'none'; default-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; worker-src 'self' blob:",
            },
        )

    return app
