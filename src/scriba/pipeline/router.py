"""Routing: decide what a blob of bytes is and how to extract it.

Cheap, CPU-only, dependency-light. The expensive OCR path is only selected for
PDFs that genuinely lack a text layer and for raw images. Everything else takes
the fast native path.
"""

from __future__ import annotations

import io

from scriba.config import Settings
from scriba.domain import DocumentKind
from scriba.logging import get_logger

log = get_logger(__name__)

_EXT_KIND = {
    "docx": DocumentKind.DOCX,
    "xlsx": DocumentKind.XLSX,
    "xlsm": DocumentKind.XLSX,
    "pptx": DocumentKind.PPTX,
    "html": DocumentKind.HTML,
    "htm": DocumentKind.HTML,
    "eml": DocumentKind.EMAIL,
    "msg": DocumentKind.EMAIL,
    "png": DocumentKind.IMAGE,
    "jpg": DocumentKind.IMAGE,
    "jpeg": DocumentKind.IMAGE,
    "tif": DocumentKind.IMAGE,
    "tiff": DocumentKind.IMAGE,
    "webp": DocumentKind.IMAGE,
}


class DocumentRouter:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def route(self, *, filename: str, content_type: str | None, data: bytes) -> DocumentKind:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

        if ext == "pdf" or (content_type or "").endswith("pdf"):
            return self._classify_pdf(data)

        kind = _EXT_KIND.get(ext)
        if kind is not None:
            return kind

        # Fall back to a content-type sniff for payloads with no extension.
        ct = content_type or ""
        if "html" in ct:
            return DocumentKind.HTML
        if ct.startswith("image/"):
            return DocumentKind.IMAGE
        if "rfc822" in ct or "message" in ct:
            return DocumentKind.EMAIL

        log.warning("router.unknown", filename=filename, content_type=content_type)
        return DocumentKind.UNKNOWN

    def _classify_pdf(self, data: bytes) -> DocumentKind:
        """Probe the text layer to split born-digital from scanned PDFs."""
        try:
            from pypdf import PdfReader
        except ImportError:  # pragma: no cover - pypdf is a core dep
            return DocumentKind.PDF_TEXT

        try:
            reader = PdfReader(io.BytesIO(data))
            pages = reader.pages[:5] or reader.pages  # sample first pages
            if not pages:
                return DocumentKind.PDF_SCANNED
            chars = sum(len((p.extract_text() or "").strip()) for p in pages)
            avg = chars / max(len(pages), 1)
        except Exception as exc:  # malformed PDF -> let OCR try
            log.warning("router.pdf_probe_failed", error=str(exc))
            return DocumentKind.PDF_SCANNED

        threshold = self._settings.pdf_text_min_chars_per_page
        kind = DocumentKind.PDF_TEXT if avg >= threshold else DocumentKind.PDF_SCANNED
        log.info("router.pdf", avg_chars_per_page=round(avg, 1), threshold=threshold, kind=kind)
        return kind
