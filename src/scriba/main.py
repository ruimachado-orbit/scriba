"""FastAPI application factory and entrypoint.

Run locally:   uvicorn scriba.main:app --app-dir src
Via Make:      make dev
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from scriba import __version__
from scriba.api.routes import router
from scriba.config import get_settings
from scriba.jobs import InMemoryJobStore
from scriba.logging import configure_logging, get_logger
from scriba.pipeline import Orchestrator


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    log = get_logger("scriba.startup")

    # Build shared singletons once and hang them off app.state.
    app.state.settings = settings
    app.state.orchestrator = Orchestrator(settings)
    app.state.job_store = InMemoryJobStore()

    log.info(
        "startup",
        version=__version__,
        env=settings.env,
        ocr_enabled=settings.ocr_enabled,
        llm_enabled=settings.llm_enabled,
    )
    yield
    log.info("shutdown")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Scriba",
        version=__version__,
        summary="Self-hosted document intelligence: native extraction + VLM OCR fallback.",
        lifespan=lifespan,
    )
    app.include_router(router)
    return app


app = create_app()
