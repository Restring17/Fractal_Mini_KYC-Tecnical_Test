"""Composition root: settings, dependencies, routers and lifespan.

Run with: `uv run uvicorn app.main:create_app --factory --log-config app/logging.json`
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.shared.config import Settings, get_settings
from app.shared.database import Database
from app.shared.health import router as health_router
from app.shared.problems import add_problem_handlers
from app.shared.request_context import REQUEST_ID_HEADER, RequestContextMiddleware


def create_app(settings: Settings | None = None, database: Database | None = None) -> FastAPI:
    settings = settings or get_settings()
    db = database or Database(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        await db.connect()
        try:
            yield
        finally:
            await db.close()

    app = FastAPI(
        title="Mini KYC API",
        version="0.1.0",
        description="Digital onboarding proof of concept: DNI extraction, verification and FAQ.",
        lifespan=lifespan,
    )
    app.state.database = db
    # The last middleware added runs first, so every response, errors included, gets CORS headers.
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Accept"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    add_problem_handlers(app)
    app.include_router(health_router)
    return app
