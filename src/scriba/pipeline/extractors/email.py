"""Email extraction.

Email bodies are already text, so this needs no model and no heavy deps. We
parse the MIME with the standard library, prefer the plain-text part, and fall
back to stripping the HTML part. Attachments are surfaced in metadata; the
orchestrator is responsible for routing them back through the pipeline.
"""

from __future__ import annotations

import email
from dataclasses import dataclass
from email.message import Message
from html.parser import HTMLParser

from scriba.domain import (
    BlockType,
    DocumentBlock,
    DocumentKind,
    ExtractionMethod,
    ParsedDocument,
    SourceMeta,
)
from scriba.logging import get_logger

from .base import RawDocument

log = get_logger(__name__)


@dataclass(slots=True)
class EmailAttachmentBlob:
    """An attachment lifted out of an email, ready to re-enter the pipeline."""

    filename: str
    content_type: str | None
    data: bytes


def iter_email_attachments(raw: bytes) -> list[EmailAttachmentBlob]:
    """Return decoded attachment parts from a raw RFC822 message.

    This is the single definition of "what counts as an attachment"; both the
    extractor (for listing names) and the orchestrator (for recursion) use it.
    """
    msg = email.message_from_bytes(raw)
    blobs: list[EmailAttachmentBlob] = []
    for part in msg.walk():
        if "attachment" not in str(part.get("Content-Disposition", "")):
            continue
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        blobs.append(
            EmailAttachmentBlob(
                filename=part.get_filename() or "attachment",
                content_type=part.get_content_type(),
                data=payload,
            )
        )
    return blobs


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._chunks: list[str] = []

    def handle_data(self, data: str) -> None:
        text = data.strip()
        if text:
            self._chunks.append(text)

    @property
    def text(self) -> str:
        return "\n".join(self._chunks)


def _html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    return parser.text


class EmailExtractor:
    def supports(self, kind: DocumentKind) -> bool:
        return kind == DocumentKind.EMAIL

    def extract(self, raw: RawDocument) -> ParsedDocument:
        msg: Message = email.message_from_bytes(raw.data)
        subject = str(msg.get("Subject", "")).strip()
        sender = str(msg.get("From", "")).strip()

        body_text = ""
        body_html = ""

        for part in msg.walk():
            if "attachment" in str(part.get("Content-Disposition", "")):
                continue
            ctype = part.get_content_type()
            if ctype == "text/plain" and not body_text:
                body_text = _decode(part)
            elif ctype == "text/html" and not body_html:
                body_html = _decode(part)

        attachments = [a.filename for a in iter_email_attachments(raw.data)]
        body = body_text or _html_to_text(body_html)
        markdown = f"# {subject}\n\n_From: {sender}_\n\n{body}".strip()

        blocks = [DocumentBlock(type=BlockType.HEADING, text=subject)] if subject else []
        if body:
            blocks.append(DocumentBlock(type=BlockType.TEXT, text=body))

        log.info("extract.email.done", attachments=len(attachments), chars=len(body))
        return ParsedDocument(
            source=SourceMeta(
                filename=raw.filename,
                content_type=raw.content_type,
                size_bytes=len(raw.data),
                sha256=raw.sha256,
            ),
            kind=DocumentKind.EMAIL,
            method=ExtractionMethod.NATIVE,
            markdown=markdown,
            blocks=blocks,
            metadata={
                "subject": subject,
                "from": sender,
                "attachments": ", ".join(attachments),
            },
        )


def _decode(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except (LookupError, TypeError):
        return payload.decode("utf-8", errors="replace")
