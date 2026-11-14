from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import storage
from app.config import get_settings
from app.db import get_engine
from app.routers import auth, submissions, users
from app.schemas import Health

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Storage may still be starting. It is not needed until M1, so never block on it.
    for attempt in range(5):
        try:
            await asyncio.to_thread(storage.ensure_container)
            break
        except Exception as exc:
            log.warning("object storage not ready (attempt %d): %s", attempt + 1, exc)
            await asyncio.sleep(1)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Underwriting workbench API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api = APIRouter(prefix="/api")

    @api.get("/health", tags=["health"])
    def health() -> Health:
        try:
            with get_engine().connect() as connection:
                connection.execute(text("SELECT 1"))
            database = "ok"
        except SQLAlchemyError:
            database = "unavailable"
        return Health(
            status="ok" if database == "ok" else "degraded",
            database=database,
            storage=storage.status(),
        )

    api.include_router(auth.router)
    api.include_router(users.router)
    api.include_router(submissions.router)
    app.include_router(api)
    return app


app = create_app()
