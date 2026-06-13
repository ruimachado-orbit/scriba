"""Orchestration: the single entry point that turns bytes into a result.

Flow:  route -> (native extract | OCR) -> optional LLM enrichment.
The orchestrator owns the extractor registry and decides the path; individual
components stay ignorant of each other.
"""

from __future__ import annotations

import hashlib

from pydantic import BaseModel, Field

from scriba.config import Settings
from scriba.domain import DocumentKind, ParsedDocument, ScribaError, UnsupportedDocument
from scriba.llm.client import StructuredLLM
from scriba.llm.schemas import DocumentInsights
from scriba.logging import get_logger

from .extractors import DoclingExtractor, EmailExtractor, iter_email_attachments
from .extractors.base import Extractor, RawDocument
from .ocr.paddle import build_ocr_backend, needs_ocr
from .router import DocumentRouter

log = get_logger(__name__)


class ProcessingResult(BaseModel):
    document: ParsedDocument
    insights: DocumentInsights | None = None
    # Results for any attachments carried by an email, processed through the
    # same pipeline. Recursive so an attached email's own attachments can nest.
    attachments: list[ProcessingResult] = Field(default_factory=list)


ProcessingResult.model_rebuild()


class Orchestrator:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._router = DocumentRouter(settings)
        self._extractors: list[Extractor] = [DoclingExtractor(), EmailExtractor()]
        self._ocr = build_ocr_backend(settings)
        self._llm = StructuredLLM(settings) if settings.llm_enabled else None

    def process(
        self,
        *,
        filename: str,
        content_type: str | None,
        data: bytes,
        enrich: bool = True,
        _depth: int = 0,
    ) -> ProcessingResult:
        sha = hashlib.sha256(data).hexdigest()
        kind = self._router.route(filename=filename, content_type=content_type, data=data)
        if kind == DocumentKind.UNKNOWN:
            raise UnsupportedDocument(f"Could not determine document type for {filename!r}.")

        raw = RawDocument(
            filename=filename,
            content_type=content_type,
            data=data,
            kind=kind,
            sha256=sha,
        )

        document = self._ocr.transcribe(raw) if needs_ocr(kind) else self._extract_native(raw)
        log.info(
            "pipeline.extracted",
            filename=filename,
            kind=kind,
            method=document.method,
            chars=len(document.markdown),
            depth=_depth,
        )

        insights: DocumentInsights | None = None
        if enrich and self._llm is not None and document.markdown.strip():
            try:
                insights = self._llm.enrich(document.markdown)
            except Exception as exc:  # enrichment is best-effort, never fatal
                log.warning("pipeline.enrich_failed", error=str(exc))

        result = ProcessingResult(document=document, insights=insights)

        if kind == DocumentKind.EMAIL and _depth < self._settings.email_max_attachment_depth:
            result.attachments = self._process_attachments(data, enrich=enrich, depth=_depth + 1)

        return result

    def _process_attachments(
        self, email_bytes: bytes, *, enrich: bool, depth: int
    ) -> list[ProcessingResult]:
        children: list[ProcessingResult] = []
        for blob in iter_email_attachments(email_bytes):
            if len(blob.data) > self._settings.max_upload_bytes:
                log.warning("pipeline.attachment_too_large", filename=blob.filename)
                continue
            try:
                child = self.process(
                    filename=blob.filename,
                    content_type=blob.content_type,
                    data=blob.data,
                    enrich=enrich,
                    _depth=depth,
                )
            except ScribaError as exc:
                # An unsupported or unreadable attachment must not fail the email.
                log.warning(
                    "pipeline.attachment_skipped", filename=blob.filename, reason=str(exc)
                )
                continue
            children.append(child)
        return children

    def _extract_native(self, raw: RawDocument) -> ParsedDocument:
        for extractor in self._extractors:
            if extractor.supports(raw.kind):
                return extractor.extract(raw)
        raise UnsupportedDocument(f"No native extractor for kind {raw.kind}.")
