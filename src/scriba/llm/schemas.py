"""Structured schemas for the LLM enrichment stage.

Every model call is constrained to one of these schemas via ``instructor`` so
the LLM can only ever return validated, typed JSON. No free-text parsing.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class DocClass(StrEnum):
    INVOICE = "invoice"
    CONTRACT = "contract"
    RECEIPT = "receipt"
    REPORT = "report"
    LETTER = "letter"
    FORM = "form"
    EMAIL = "email"
    SPREADSHEET = "spreadsheet"
    OTHER = "other"


class Entity(BaseModel):
    label: str = Field(description="Entity type, e.g. 'organisation', 'date', 'total_amount'.")
    value: str = Field(description="The extracted value, verbatim from the document.")


class DocumentInsights(BaseModel):
    """Structured enrichment returned by the LLM for a parsed document."""

    doc_class: DocClass = Field(description="Best-fit document category.")
    language: str = Field(description="ISO 639-1 code of the dominant language, e.g. 'pt'.")
    confidence: float = Field(ge=0.0, le=1.0, description="Model confidence in the classification.")
    summary: str = Field(description="One or two sentence summary, in the document's language.")
    entities: list[Entity] = Field(
        default_factory=list,
        description="Salient structured fields extracted from the content.",
    )
