"""Job lifecycle for asynchronous ingestion.

Ingestion can be slow (OCR + LLM), so the API accepts work, returns a job id
immediately, and processes in the background. The store is abstracted behind a
Protocol; the default is in-memory. Swap in a Redis/RQ-backed implementation
for multi-worker or durable deployments without touching the API layer.
"""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, Field

from scriba.pipeline import ProcessingResult


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Job(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    status: JobStatus = JobStatus.QUEUED
    filename: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    result: ProcessingResult | None = None
    error: str | None = None


class JobStore(Protocol):
    def create(self, filename: str) -> Job: ...
    def get(self, job_id: str) -> Job | None: ...
    def update(self, job: Job) -> None: ...


class InMemoryJobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, filename: str) -> Job:
        job = Job(filename=filename)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def update(self, job: Job) -> None:
        job.updated_at = datetime.now(UTC)
        with self._lock:
            self._jobs[job.id] = job
