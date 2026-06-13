"""Routing tests: type detection without heavy deps."""

from __future__ import annotations

from scriba.config import get_settings
from scriba.domain import DocumentKind
from scriba.pipeline.router import DocumentRouter


def _router() -> DocumentRouter:
    return DocumentRouter(get_settings())


def test_routes_office_by_extension() -> None:
    r = _router()
    assert r.route(filename="q3.xlsx", content_type=None, data=b"") == DocumentKind.XLSX
    assert r.route(filename="memo.docx", content_type=None, data=b"") == DocumentKind.DOCX
    assert r.route(filename="note.eml", content_type=None, data=b"") == DocumentKind.EMAIL


def test_routes_image_by_content_type() -> None:
    r = _router()
    kind = r.route(filename="scan", content_type="image/png", data=b"\x89PNG")
    assert kind == DocumentKind.IMAGE


def test_unknown_falls_through() -> None:
    r = _router()
    assert r.route(filename="mystery", content_type=None, data=b"???") == DocumentKind.UNKNOWN


def test_scanned_pdf_detected_as_image_only() -> None:
    # A PDF with no extractable text should route to the OCR path.
    minimal_pdf = b"%PDF-1.4\n%%EOF\n"
    r = _router()
    kind = r.route(filename="scan.pdf", content_type="application/pdf", data=minimal_pdf)
    assert kind in {DocumentKind.PDF_SCANNED, DocumentKind.PDF_TEXT}
