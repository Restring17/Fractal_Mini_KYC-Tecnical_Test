"""Composition root: settings, dependencies, routers and lifespan.

Run with: `uv run uvicorn app.main:create_app --factory --log-config app/logging.json`
"""

import asyncio
from collections.abc import AsyncGenerator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from limits import RateLimitItemPerMinute

from app.onboarding.adapters.mysql_repository import MySqlAttemptRepository
from app.onboarding.adapters.opencv_image import OpenCvImageInspector
from app.onboarding.adapters.providers import create_document_extractor
from app.onboarding.domain.checks import default_checks
from app.onboarding.domain.evaluation import StatusThresholds, evaluate_attempt
from app.onboarding.ports import DocumentExtractor
from app.onboarding.router import add_error_handlers as add_onboarding_error_handlers
from app.onboarding.router import router as onboarding_router
from app.onboarding.service import GetAttemptDetail, ListAttempts, VerifyIdentity
from app.shared.config import Settings, get_settings
from app.shared.database import Database
from app.shared.health import router as health_router
from app.shared.problems import add_problem_handlers
from app.shared.rate_limit import RateLimitMiddleware
from app.shared.request_context import REQUEST_ID_HEADER, RequestContextMiddleware

# `asyncio.to_thread` inspects and re-encodes the images. A 25 MP image takes about 170 MB, so
# the default of up to 32 threads could exhaust the memory.
_MAX_IMAGE_THREADS = 3

# Per client IP (RNF-15).
_RATE_LIMITS = {
    ("POST", "/api/v1/verifications"): RateLimitItemPerMinute(10),
    ("POST", "/api/v1/faq/questions"): RateLimitItemPerMinute(20),
}


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    extractor: DocumentExtractor | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    db = database or Database(settings)
    document_extractor = extractor or create_document_extractor(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(_MAX_IMAGE_THREADS))
        await db.connect()
        try:
            yield
        finally:
            try:
                await document_extractor.close()
            finally:
                await db.close()

    app = FastAPI(
        title="Mini KYC API",
        version="0.1.0",
        description="Digital onboarding proof of concept: DNI extraction, verification and FAQ.",
        lifespan=lifespan,
    )
    attempts = MySqlAttemptRepository(db)
    app.state.database = db
    app.state.verify_identity = VerifyIdentity(
        inspector=OpenCvImageInspector(settings.sharpness_min),
        extractor=document_extractor,
        attempts=attempts,
        evaluate=partial(
            evaluate_attempt,
            checks=default_checks(settings.sharpness_optimal),
            thresholds=StatusThresholds(settings.score_reject, settings.score_verify),
        ),
    )
    app.state.list_attempts = ListAttempts(attempts)
    app.state.get_attempt_detail = GetAttemptDetail(attempts)
    # The last middleware added runs first, so every response, errors included, gets CORS headers.
    app.add_middleware(RateLimitMiddleware, limits=_RATE_LIMITS)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Accept"],
        expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
    )
    add_problem_handlers(app)
    add_onboarding_error_handlers(app)
    app.include_router(health_router)
    app.include_router(onboarding_router)
    return app
