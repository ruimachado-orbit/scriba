"""Native extraction via Docling for text-bearing formats.

Handles DOCX, XLSX, PPTX, HTML and born-digital PDFs. Docling is a heavy,
lazily-imported dependency (the ``ml`` extra); if it is absent we raise a clear
:class:`ExtractorUnavailable` rather than failing obscurely.
"""

from __future__ import annotations

from scriba.domain import (
    BlockType,
    DocumentBlock,
    DocumentKind,
    ExtractionMethod,
    ExtractorUnavailable,
    ParsedDocument,
    SourceMeta,
)
from scriba.logging import get_logger

from .base import RawDocument

log = get_logger(__name__)

_NATIVE_KINDS = {
    DocumentKind.DOCX,
    DocumentKind.XLSX,
    DocumentKind.PPTX,
    DocumentKind.HTML,
    DocumentKind.PDF_TEXT,
}

_DOCLING_BLOCK_MAP = {
    "section_header": BlockType.HEADING,
    "title": BlockType.HEADING,
    "table": BlockType.TABLE,
    "list_item": BlockType.LIST,
    "picture": BlockType.FIGURE,
    "formula": BlockType.FORMULA,
    "code": BlockType.CODE,
}


class DoclingExtractor:
    def __init__(self) -> None:
        self._converter = None

    def supports(self, kind: DocumentKind) -> bool:
        return kind in _NATIVE_KINDS

    def _ensure_converter(self):  # type: ignore[no-untyped-def]
        if self._converter is not None:
            return self._converter
        try:
            from docling.document_converter import DocumentConverter
        except ImportError as exc:
            raise ExtractorUnavailable(
                "Docling is not installed. Build with ML=true or run `make install-ml`."
            ) from exc
        self._converter = DocumentConverter()
        return self._converter

    def extract(self, raw: RawDocument) -> ParsedDocument:
        from docling.datamodel.base_models import DocumentStream

        converter = self._ensure_converter()
        import io

        stream = DocumentStream(name=raw.filename, stream=io.BytesIO(raw.data))
        log.info("extract.docling.start", filename=raw.filename, kind=raw.kind)
        result = converter.convert(stream)
        doc = result.document

        blocks: list[DocumentBlock] = []
        for item, _level in doc.iterate_items():
            label = getattr(item, "label", "") or ""
            text = (getattr(item, "text", "") or "").strip()
            if not text:
                continue
            blocks.append(
                DocumentBlock(
                    type=_DOCLING_BLOCK_MAP.get(str(label), BlockType.TEXT),
                    text=text,
                )
            )

        return ParsedDocument(
            source=SourceMeta(
                filename=raw.filename,
                content_type=raw.content_type,
                size_bytes=len(raw.data),
                sha256=raw.sha256,
            ),
            kind=raw.kind,
            method=ExtractionMethod.NATIVE,
            markdown=doc.export_to_markdown(),
            blocks=blocks,
        )
