"""Centralized configuration.

All settings come from environment variables (or .env), prefixed with
``SCRIBA_`` where they belong to the service. This is the single typed entry
point for configuration; nothing else in the codebase reads os.environ.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="SCRIBA_",
        extra="ignore",
    )

    # --- API ---
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "INFO"
    env: Literal["local", "staging", "production"] = "local"
    ingest_token: str = "change-me-please"
    max_upload_mb: int = 50

    # --- Routing ---
    pdf_text_min_chars_per_page: int = 50
    # How many levels of email attachments to follow. 1 = process the
    # attachments of an incoming email, but not attachments-of-attachments.
    email_max_attachment_depth: int = 1

    # --- OCR ---
    ocr_enabled: bool = True
    ocr_backend: Literal["paddleocr_vl", "noop"] = "paddleocr_vl"
    ocr_device: Literal["cuda", "cpu"] = "cuda"
    ocr_lang: str = "pt"
    ocr_server_url: str = ""
    ocr_model_cache: str = "/models"

    # --- LLM enrichment ---
    llm_enabled: bool = False
    llm_base_url: str = "http://host.containers.internal:11434/v1"
    llm_api_key: str = "not-needed-for-local"
    llm_model: str = "qwen2.5:7b-instruct"
    llm_timeout_s: int = 60

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    api_internal_url: str = Field(
        default="http://api:8000",
        description="How n8n reaches this service on the compose network.",
    )


@lru_cache
def get_settings() -> Settings:
    """Cached accessor so settings are parsed once per process."""
    return Settings()
