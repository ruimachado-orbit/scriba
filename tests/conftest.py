"""Shared test fixtures."""

from __future__ import annotations

import os

import pytest

# Force a known token and disable heavy stages before settings are imported.
os.environ.setdefault("SCRIBA_INGEST_TOKEN", "test-token")
os.environ.setdefault("SCRIBA_OCR_ENABLED", "false")
os.environ.setdefault("SCRIBA_OCR_BACKEND", "noop")
os.environ.setdefault("SCRIBA_LLM_ENABLED", "false")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from scriba.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"X-Ingest-Token": "test-token"}
