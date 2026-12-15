from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app import llm, storage
from app.agent import work as agent_work
from app.config import HEALTH_CHECKS, get_settings
from app.db import get_engine
from app.intake import startup as intake_startup
from app.routers import (
    agent,
    agent_config,
    auth,
    brokers,
    clearance,
    config,
    documents,
    facts,
    feedback,
    followups,
    guide,
    handoff,
    ingestion,
    intake,
    key_figures,
    operations,
    playbook,
    portfolio,
    property,
    risk,
    rows,
    submissions,
    suggestions,
    triage,
    unattended,
    users,
    views,
)
from app.schemas import Health
from app.suggestions import mail as suggestion_mail
from app.workflow import version as version_guard

log = logging.getLogger(__name__)


def database_status() -> str:
    """Whether the database answers, for the health check."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return "ok"
    except SQLAlchemyError:
        return "unavailable"


# The health check reads the database one call at a time, on a connection the pool keeps
# for it (`app.config.HEALTH_CHECKS`). Other calls wait for their turn without holding a
# thread, so a burst of probes can neither take the threads requests need nor go past
# the pool.
DatabaseStatus = Annotated[str, Depends(database_status, max_concurrency=HEALTH_CHECKS)]


def _log_to_stderr() -> None:
    """The workbench's own messages (stored sample emails, a reading that failed) reach
    the container's log at INFO, beside uvicorn's. Without this they were dropped."""
    workbench = logging.getLogger("app")
    workbench.setLevel(logging.INFO)
    # Only when nothing else writes them out (pytest, for one, has its own handlers).
    if not workbench.handlers and not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
        workbench.addHandler(handler)


async def _start_development_services() -> None:
    _log_to_stderr()
    # Storage may still be starting. Do not block start-up on it.
    for attempt in range(5):
        try:
            await asyncio.to_thread(storage.ensure_container)
            break
        except Exception as exc:
            log.warning("object storage not ready (attempt %d): %s", attempt + 1, exc)
            await asyncio.sleep(1)
    intake_startup.start_in_background()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if not get_settings().installed_org:
        await _start_development_services()
    await asyncio.to_thread(agent_work.reap_in_new_session)  # runs a stop left working (A11)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        openapi_url=None if get_settings().installed_org else "/openapi.json",
        title="Underwriting workbench API",
        version="0.1.0",
        lifespan=lifespan,
        dependencies=[Depends(version_guard.read_expected_version)],
    )

    @app.middleware("http")
    async def upload_bound(request: Request, call_next: RequestResponseEndpoint) -> Response:
        if any("multipart/" in value.lower() for value in request.headers.getlist("content-type")):
            lengths = request.headers.getlist("content-length")
            if (
                len(lengths) != 1
                or len(lengths[0]) > 10
                or not lengths[0].isdecimal()
                or "transfer-encoding" in request.headers
                or int(lengths[0]) > 41 * 1024**2
            ):
                return JSONResponse({"detail": "Upload requires a bounded length"}, 413)
        return await call_next(request)

    @app.exception_handler(version_guard.FileChanged)
    def file_changed(request: Request, exc: version_guard.FileChanged) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": version_guard.FILE_CHANGED_MESSAGE,
                "code": version_guard.FILE_CHANGED,
                "version": exc.current,
                "submission_id": str(exc.submission_id),
            },
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api = APIRouter(prefix="/api")

    @api.get("/health", tags=["health"])
    def health(database: DatabaseStatus) -> Health:
        store = storage.status()
        return Health(
            status="ok" if database == "ok" and store in ("local", "ok") else "degraded",
            database=database,
            storage=store,
            model=llm.status(),
            model_route=llm.route(),
            suggestion_mail=suggestion_mail.status(),
        )

    api.include_router(auth.router)
    api.include_router(users.router)
    api.include_router(submissions.router)
    api.include_router(intake.router)
    api.include_router(brokers.router)
    api.include_router(documents.router)
    api.include_router(facts.router)
    api.include_router(views.router)
    api.include_router(feedback.router)
    api.include_router(config.router)
    api.include_router(clearance.router)
    api.include_router(guide.router)
    api.include_router(playbook.router)
    api.include_router(triage.router)
    api.include_router(rows.router)
    api.include_router(risk.router)
    api.include_router(handoff.router)
    api.include_router(portfolio.router)
    api.include_router(operations.router)
    api.include_router(ingestion.router)
    api.include_router(property.router)
    api.include_router(unattended.router)
    api.include_router(followups.router)
    api.include_router(suggestions.router)
    api.include_router(agent_config.router)  # the skill files, the agent's settings
    api.include_router(key_figures.router)  # the overview's key figures
    api.include_router(agent.router)  # the run
    app.include_router(api)
    return app


app = create_app()
