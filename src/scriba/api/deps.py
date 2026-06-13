"""API dependencies: auth and shared singletons.

The orchestrator and job store are created once at startup and stored on
``app.state``; these helpers expose them to routes and enforce the shared-token
auth that protects ingestion endpoints.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from scriba.config import Settings, get_settings
from scriba.jobs import JobStore
from scriba.pipeline import Orchestrator


def get_orchestrator(request: Request) -> Orchestrator:
    return request.app.state.orchestrator


def get_job_store(request: Request) -> JobStore:
    return request.app.state.job_store


def require_token(
    settings: Annotated[Settings, Depends(get_settings)],
    x_ingest_token: Annotated[str | None, Header()] = None,
) -> None:
    if not x_ingest_token or x_ingest_token != settings.ingest_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid X-Ingest-Token.",
        )


SettingsDep = Annotated[Settings, Depends(get_settings)]
OrchestratorDep = Annotated[Orchestrator, Depends(get_orchestrator)]
JobStoreDep = Annotated[JobStore, Depends(get_job_store)]
TokenGuard = Depends(require_token)
