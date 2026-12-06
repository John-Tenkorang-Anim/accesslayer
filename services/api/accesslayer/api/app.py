"""FastAPI application factory.

Run locally:  uvicorn accesslayer.api.app:app --reload
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from accesslayer import __version__
from accesslayer.ai import connection
from accesslayer.api.accounts import router as accounts_router
from accesslayer.api.ai_settings import router as ai_settings_router
from accesslayer.api.routes import router
from accesslayer.api.study import router as study_router
from accesslayer.config import get_settings
from accesslayer.db import init_db
from accesslayer.logging_setup import configure_logging

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    init_db()
    worker = None
    if settings.embedded_worker:
        from accesslayer.jobs.worker import start_embedded_worker

        worker = start_embedded_worker()
    conn = connection.current(settings)
    log.info(
        "AccessLayer API %s ready (AI: %s)",
        __version__,
        f"{conn.model}, connected in the {conn.source}" if conn else "not connected",
    )
    yield
    if worker is not None:
        worker.stop()


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(title="AccessLayer API", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_credentials=True,
        allow_headers=["*"],
    )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # Keep the error shape the same as other errors: one readable sentence.
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", [])[1:]) or "request"
        return JSONResponse(
            status_code=422,
            content={"detail": f"Please check {field}: {first.get('msg', 'invalid value')}."},
        )

    app.include_router(accounts_router)
    app.include_router(router)
    app.include_router(study_router)
    app.include_router(ai_settings_router)
    return app


app = create_app()
