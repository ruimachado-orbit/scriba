"""HTTP routes.

* ``GET  /health``                  liveness + capability report
* ``POST /api/v1/ingest``           multipart file upload (used by anyone)
* ``POST /api/v1/email/ingest``     structured email payload (used by n8n)
* ``GET  /api/v1/jobs/{job_id}``    poll job status / fetch result

Ingestion is asynchronous: the endpoint queues a job and returns a 202 with a
status URL. Processing runs in a background task.
"""

from __future__ import annotations

import base64
from email.message import EmailMessage

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Request, UploadFile, status

from scriba import __version__
from scriba.domain import ScribaError
from scriba.jobs import Job, JobStatus, JobStore
from scriba.logging import get_logger
from scriba.pipeline import Orchestrator

from .deps import JobStoreDep, OrchestratorDep, SettingsDep, TokenGuard
from .schemas import (
    EmailIngestRequest,
    HealthResponse,
    IngestAccepted,
    JobView,
)

log = get_logger(__name__)

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["meta"])
def health(settings: SettingsDep) -> HealthResponse:
    return HealthResponse(
        version=__version__,
        env=settings.env,
        ocr_enabled=settings.ocr_enabled,
        llm_enabled=settings.llm_enabled,
    )


def _run_job(
    *,
    orchestrator: Orchestrator,
    store: JobStore,
    job: Job,
    filename: str,
    content_type: str | None,
    data: bytes,
    enrich: bool,
) -> None:
    job.status = JobStatus.RUNNING
    store.update(job)
    try:
        result = orchestrator.process(
            filename=filename, content_type=content_type, data=data, enrich=enrich
        )
        job.result = result
        job.status = JobStatus.SUCCEEDED
    except ScribaError as exc:
        job.error = str(exc)
        job.status = JobStatus.FAILED
        log.warning("job.failed", job_id=job.id, error=str(exc))
    except Exception as exc:  # unexpected: record and surface, do not crash worker
        job.error = f"unexpected: {exc}"
        job.status = JobStatus.FAILED
        log.error("job.crashed", job_id=job.id, error=str(exc))
    finally:
        store.update(job)


def _accept(request: Request, job: Job) -> IngestAccepted:
    return IngestAccepted(
        job_id=job.id,
        status=job.status,
        status_url=str(request.url_for("get_job", job_id=job.id)),
    )


@router.post(
    "/api/v1/ingest",
    response_model=IngestAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[TokenGuard],
    tags=["ingest"],
)
async def ingest_file(
    request: Request,
    background: BackgroundTasks,
    orchestrator: OrchestratorDep,
    store: JobStoreDep,
    settings: SettingsDep,
    file: UploadFile = File(...),
    enrich: bool = True,
) -> IngestAccepted:
    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.max_upload_mb} MB limit.",
        )
    job = store.create(filename=file.filename or "upload")
    background.add_task(
        _run_job,
        orchestrator=orchestrator,
        store=store,
        job=job,
        filename=file.filename or "upload",
        content_type=file.content_type,
        data=data,
        enrich=enrich,
    )
    return _accept(request, job)


@router.post(
    "/api/v1/email/ingest",
    response_model=IngestAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[TokenGuard],
    tags=["ingest"],
)
async def ingest_email(
    request: Request,
    background: BackgroundTasks,
    payload: EmailIngestRequest,
    orchestrator: OrchestratorDep,
    store: JobStoreDep,
) -> IngestAccepted:
    # Prefer the original .eml; otherwise build a minimal RFC822 message so the
    # same EmailExtractor handles both paths identically.
    if payload.raw_rfc822:
        data = base64.b64decode(payload.raw_rfc822)
    else:
        msg = EmailMessage()
        msg["Subject"] = payload.subject
        msg["From"] = payload.sender
        if payload.body_html and not payload.body_text:
            msg.set_content("(see HTML part)")
            msg.add_alternative(payload.body_html, subtype="html")
        else:
            msg.set_content(payload.body_text or "")
        # Embed n8n-supplied attachments so the .eml and structured paths
        # converge on one representation the orchestrator can recurse into.
        for att in payload.attachments:
            maintype, _, subtype = (att.content_type or "application/octet-stream").partition("/")
            # The stdlib content manager expects an EmailMessage (not bytes) for
            # message/* parts; attach those as opaque bytes. Routing re-detects
            # the real type from the filename, so nothing is lost.
            if maintype == "message":
                maintype, subtype = "application", "octet-stream"
            msg.add_attachment(
                base64.b64decode(att.content_base64),
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=att.filename,
            )
        data = msg.as_bytes()

    filename = f"{(payload.subject or 'email')[:64]}.eml"
    job = store.create(filename=filename)
    background.add_task(
        _run_job,
        orchestrator=orchestrator,
        store=store,
        job=job,
        filename=filename,
        content_type="message/rfc822",
        data=data,
        enrich=payload.enrich,
    )
    return _accept(request, job)


@router.get(
    "/api/v1/jobs/{job_id}",
    response_model=JobView,
    name="get_job",
    tags=["jobs"],
)
def get_job(job_id: str, store: JobStoreDep) -> JobView:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return JobView(
        job_id=job.id,
        status=job.status,
        filename=job.filename,
        document=job.result.document if job.result else None,
        insights=job.result.insights if job.result else None,
        attachments=job.result.attachments if job.result else [],
        error=job.error,
    )
