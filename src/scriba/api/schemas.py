"""API transport schemas.

Request and response bodies for the HTTP layer. Domain models are reused for
results so there is one representation of a parsed document end to end.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from scriba.domain import ParsedDocument
from scriba.jobs import JobStatus
from scriba.llm.schemas import DocumentInsights
from scriba.pipeline import ProcessingResult


class IngestAccepted(BaseModel):
    """Returned immediately when work is queued."""

    job_id: str
    status: JobStatus
    status_url: str


class JobView(BaseModel):
    """Full job state, including the result once processing completes."""

    job_id: str
    status: JobStatus
    filename: str
    document: ParsedDocument | None = None
    insights: DocumentInsights | None = None
    attachments: list[ProcessingResult] = Field(default_factory=list)
    error: str | None = None


class EmailAttachment(BaseModel):
    filename: str
    content_type: str | None = None
    content_base64: str = Field(description="Base64-encoded attachment bytes.")


class EmailIngestRequest(BaseModel):
    """Payload posted by n8n's IMAP trigger. The raw .eml is preferred; if it
    is absent we synthesize a message from the structured fields."""

    subject: str = ""
    sender: str = Field(default="", alias="from")
    body_text: str = ""
    body_html: str = ""
    raw_rfc822: str | None = Field(
        default=None, description="Base64-encoded original .eml, if available."
    )
    attachments: list[EmailAttachment] = Field(default_factory=list)
    enrich: bool = True

    model_config = {"populate_by_name": True}


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    env: str
    ocr_enabled: bool
    llm_enabled: bool
