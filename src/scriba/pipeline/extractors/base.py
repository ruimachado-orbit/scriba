"""Extractor contract.

Every extractor consumes a :class:`RawDocument` and returns a normalized
:class:`ParsedDocument`. Implementations live alongside this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from scriba.domain import DocumentKind, ParsedDocument


@dataclass(slots=True)
class RawDocument:
    filename: str
    content_type: str | None
    data: bytes
    kind: DocumentKind
    sha256: str


@runtime_checkable
class Extractor(Protocol):
    def supports(self, kind: DocumentKind) -> bool: ...

    def extract(self, raw: RawDocument) -> ParsedDocument: ...
