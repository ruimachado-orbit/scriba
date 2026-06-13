"""Structured LLM client.

Thin wrapper over an OpenAI-compatible endpoint using ``instructor`` to force
schema-validated outputs. Because it speaks the OpenAI protocol, it points at a
local vLLM / Ollama server just as happily as a hosted provider. The heavy
imports are lazy so the service runs with LLM enrichment disabled and the
``llm`` extra uninstalled.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from scriba.config import Settings
from scriba.logging import get_logger

from .schemas import DocumentInsights

if TYPE_CHECKING:  # pragma: no cover
    import instructor

log = get_logger(__name__)

_SYSTEM_PROMPT = (
    "You are a document analysis function. You receive the extracted text of a "
    "single document and return structured metadata. Preserve the document's "
    "original language in the summary. Extract values verbatim; never invent "
    "fields that are not present."
)

# Cap the text we hand the model so a 200-page PDF does not blow the context.
_MAX_CHARS = 24_000


class StructuredLLM:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: instructor.Instructor | None = None

    def _ensure_client(self) -> instructor.Instructor:
        if self._client is not None:
            return self._client
        try:
            import instructor
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "LLM enrichment enabled but the 'llm' extra is not installed. "
                "Run `make install` (which includes [llm])."
            ) from exc

        base = OpenAI(
            base_url=self._settings.llm_base_url,
            api_key=self._settings.llm_api_key,
            timeout=self._settings.llm_timeout_s,
        )
        self._client = instructor.from_openai(base)
        return self._client

    def enrich(self, text: str) -> DocumentInsights:
        """Classify and extract structured fields from document text."""
        client = self._ensure_client()
        payload = text[:_MAX_CHARS]
        log.info("llm.enrich.start", model=self._settings.llm_model, chars=len(payload))
        result: DocumentInsights = client.chat.completions.create(
            model=self._settings.llm_model,
            response_model=DocumentInsights,
            max_retries=2,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": payload},
            ],
        )
        log.info("llm.enrich.done", doc_class=result.doc_class, confidence=result.confidence)
        return result
