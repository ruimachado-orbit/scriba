"""OCR backend: PaddleOCR-VL for scanned PDFs and raw images.

This is the only stage that touches the GPU. Two modes:

* in-process  - load PaddleOCR-VL inside the worker (set SCRIBA_OCR_SERVER_URL empty)
* server      - call a separate vLLM/SGLang PaddleOCR-VL server over HTTP

Both are lazily wired so the core service and tests run without the ``ml``
extra. A ``noop`` backend is provided for environments without OCR.
"""

from __future__ import annotations

from typing import Protocol

from scriba.config import Settings
from scriba.domain import (
    DocumentKind,
    ExtractionMethod,
    ExtractorUnavailable,
    ParsedDocument,
    SourceMeta,
)
from scriba.logging import get_logger

from ..extractors.base import RawDocument

log = get_logger(__name__)

_OCR_KINDS = {DocumentKind.PDF_SCANNED, DocumentKind.IMAGE}


class OcrBackend(Protocol):
    def transcribe(self, raw: RawDocument) -> ParsedDocument: ...


class NoopOcr:
    """Used when OCR is disabled. Returns an empty parse with a clear marker."""

    def transcribe(self, raw: RawDocument) -> ParsedDocument:
        log.warning("ocr.noop", filename=raw.filename)
        return _empty(raw, note="ocr_disabled")


class PaddleOcrVL:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._pipeline = None

    def _ensure_pipeline(self):  # type: ignore[no-untyped-def]
        if self._pipeline is not None:
            return self._pipeline
        try:
            from paddleocr import PaddleOCRVL
        except ImportError as exc:
            raise ExtractorUnavailable(
                "paddleocr-vl is not installed. Build with ML=true or run `make install-ml`."
            ) from exc
        log.info("ocr.load", device=self._settings.ocr_device, lang=self._settings.ocr_lang)
        self._pipeline = PaddleOCRVL()
        return self._pipeline

    def transcribe(self, raw: RawDocument) -> ParsedDocument:
        if self._settings.ocr_server_url:
            markdown = self._transcribe_via_server(raw)
        else:
            markdown = self._transcribe_in_process(raw)
        return ParsedDocument(
            source=SourceMeta(
                filename=raw.filename,
                content_type=raw.content_type,
                size_bytes=len(raw.data),
                sha256=raw.sha256,
            ),
            kind=raw.kind,
            method=ExtractionMethod.OCR,
            language=self._settings.ocr_lang,
            markdown=markdown,
        )

    def _transcribe_in_process(self, raw: RawDocument) -> str:
        import tempfile

        pipeline = self._ensure_pipeline()
        suffix = ".pdf" if raw.kind == DocumentKind.PDF_SCANNED else ".png"
        with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
            tmp.write(raw.data)
            tmp.flush()
            outputs = pipeline.predict(tmp.name)
        return "\n\n".join(getattr(o, "markdown", "") or "" for o in outputs).strip()

    def _transcribe_via_server(self, raw: RawDocument) -> str:
        import base64

        import httpx

        b64 = base64.b64encode(raw.data).decode()
        resp = httpx.post(
            f"{self._settings.ocr_server_url.rstrip('/')}/predict",
            json={"document": b64, "filename": raw.filename, "lang": self._settings.ocr_lang},
            timeout=300,
        )
        resp.raise_for_status()
        return str(resp.json().get("markdown", "")).strip()


def build_ocr_backend(settings: Settings) -> OcrBackend:
    if not settings.ocr_enabled or settings.ocr_backend == "noop":
        return NoopOcr()
    return PaddleOcrVL(settings)


def needs_ocr(kind: DocumentKind) -> bool:
    return kind in _OCR_KINDS


def _empty(raw: RawDocument, note: str) -> ParsedDocument:
    return ParsedDocument(
        source=SourceMeta(
            filename=raw.filename,
            content_type=raw.content_type,
            size_bytes=len(raw.data),
            sha256=raw.sha256,
        ),
        kind=raw.kind,
        method=ExtractionMethod.OCR,
        metadata={"note": note},
    )
