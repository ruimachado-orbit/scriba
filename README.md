# Scriba

Self-hosted document intelligence. Scriba ingests **PDFs, Word, Excel, and email
bodies**, extracts clean structured text, and falls back to **VLM OCR only when a
document is actually scanned**. It exposes a typed HTTP API and is triggered on
email arrival through **n8n**. Optional LLM enrichment returns schema-validated
structured metadata. Everything runs on your own infrastructure.

## Why this shape

Most inputs (Office files, email bodies, born-digital PDFs) already carry a text
layer, so they take a fast CPU-only native path via **Docling**. Only genuinely
scanned PDFs and raw images hit the GPU OCR stage (**PaddleOCR-VL**, multilingual
incl. Portuguese). This keeps throughput high and cost low: native parsing runs at
thousands of pages/minute, OCR at tens-to-hundreds.

```
                         ┌────────────────────────────────────────────┐
  IMAP mailbox ──▶ n8n ──┤ POST /api/v1/email/ingest                   │
                         │                                              │
  HTTP client  ─────────┤ POST /api/v1/ingest  (multipart upload)      │
                         └───────────────┬──────────────────────────────┘
                                         ▼
                              Router (type + text-layer probe)
                                ┌────────┴─────────┐
                         native │                  │ scanned / image
                                ▼                  ▼
                    Docling (PDF/DOCX/XLSX/   PaddleOCR-VL (GPU)
                     PPTX/HTML/email)
                                └────────┬─────────┘
                                         ▼
                          ParsedDocument (markdown + blocks)
                                         ▼
                       Optional LLM enrichment (structured I/O)
                                         ▼
                            GET /api/v1/jobs/{id}  -> result
```

## Quickstart (local)

```bash
make setup        # creates .env, installs core + dev deps into .venv
make dev          # runs the API at http://localhost:8000 (docs at /docs)
make test         # runs the suite
./scripts/smoke.sh
```

Document processing needs the heavy stack:

```bash
make install-ml   # adds docling + paddleocr-vl
```

## Full stack (Podman)

```bash
make env                       # create .env, then edit the secrets
make up                        # builds + starts api and n8n
make n8n-import                # loads the email-ingest workflow into n8n
# open http://localhost:5678, add your IMAP credential, activate the workflow
```

For GPU OCR: build the image on a CUDA base, set `SCRIBA_OCR_DEVICE=cuda`, and
uncomment the `devices:` block in `compose.yaml` (needs the NVIDIA container
toolkit / CDI).

## API

| Method | Path                     | Purpose                                  |
|--------|--------------------------|------------------------------------------|
| GET    | `/health`                | Liveness + capability report             |
| POST   | `/api/v1/ingest`         | Multipart file upload (any caller)       |
| POST   | `/api/v1/email/ingest`   | Structured email payload (used by n8n)   |
| GET    | `/api/v1/jobs/{job_id}`  | Poll status, fetch result                |

Ingestion is asynchronous: endpoints return `202` with a `status_url`. All
ingest endpoints require the `X-Ingest-Token` header (value = `SCRIBA_INGEST_TOKEN`).

Email attachments are processed automatically: each attachment is lifted out of
the message and re-routed through the same pipeline, so an incoming email with a
PDF or scanned invoice returns a parsed result for the body plus a nested result
per attachment (`attachments[]` in the job view). Depth is bounded by
`SCRIBA_EMAIL_MAX_ATTACHMENT_DEPTH` (default 1); oversized or unsupported
attachments are skipped with a log line rather than failing the job.

## Configuration

Everything is driven by `.env` (see `.env.example`) and read once through
`src/scriba/config.py`. Nothing else reads the environment directly.

## Layout

```
src/scriba/
  config.py            typed settings (pydantic-settings)
  main.py              FastAPI app + lifespan wiring
  api/                 routes, schemas, auth deps
  domain/              ParsedDocument and shared models
  pipeline/
    router.py          type detection + PDF text-layer probe
    orchestrator.py    route -> extract|OCR -> enrich
    extractors/        docling (office/pdf) + email (stdlib)
    ocr/               PaddleOCR-VL backend (in-process or server)
  llm/                 structured enrichment (instructor + pydantic)
  jobs/                async job lifecycle (in-memory, swappable)
n8n/workflows/         importable email-ingest workflow
```

## Scaling notes

* The in-memory `JobStore` is fine for a single instance. For multiple API
  workers or durability, implement the `JobStore` protocol over Redis/RQ and
  move `_run_job` into a queue consumer. The API layer does not change.
* Run PaddleOCR-VL as a separate vLLM server and set `SCRIBA_OCR_SERVER_URL`
  to decouple GPU capacity from the API.
