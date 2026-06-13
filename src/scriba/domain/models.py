"""Core domain models shared across the pipeline.

These are deliberately transport-agnostic: the API layer maps to/from these,
and every extractor produces a :class:`ParsedDocument`.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class DocumentKind(StrEnum):
    PDF_TEXT = "pdf_text"        # born-digital PDF with a usable text layer
    PDF_SCANNED = "pdf_scanned"  # image-only PDF -> needs OCR
    DOCX = "docx"
    XLSX = "xlsx"
    PPTX = "pptx"
    HTML = "html"
    EMAIL = "email"
    IMAGE = "image"
    UNKNOWN = "unknown"


class ExtractionMethod(StrEnum):
    NATIVE = "native"  # text read directly, no model inference
    OCR = "ocr"        # vision model transcription
    HYBRID = "hybrid"  # native body + OCR on embedded images


class BlockType(StrEnum):
    TEXT = "text"
    HEADING = "heading"
    TABLE = "table"
    LIST = "list"
    FIGURE = "figure"
    FORMULA = "formula"
    CODE = "code"


class BoundingBox(BaseModel):
    page: int
    x0: float
    y0: float
    x1: float
    y1: float


class DocumentBlock(BaseModel):
    """A single structural element with provenance back to the source page."""

    type: BlockType
    text: str
    page: int | None = None
    bbox: BoundingBox | None = None


class SourceMeta(BaseModel):
    filename: str
    content_type: str | None = None
    size_bytes: int
    sha256: str


class ParsedDocument(BaseModel):
    """Normalized output of any extractor: structured + markdown."""

    source: SourceMeta
    kind: DocumentKind
    method: ExtractionMethod
    language: str | None = None
    markdown: str = ""
    blocks: list[DocumentBlock] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.markdown


# --- domain errors -----------------------------------------------------------


class ScribaError(Exception):
    """Base class for expected, surfaced pipeline errors."""


class UnsupportedDocument(ScribaError):
    """The input could not be mapped to a known DocumentKind."""


class ExtractorUnavailable(ScribaError):
    """A required backend (e.g. docling / paddleocr-vl) is not installed."""
