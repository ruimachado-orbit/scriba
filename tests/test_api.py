"""API tests. The email path runs fully (native extraction, no ML deps)."""

from __future__ import annotations

import time


def test_health(client) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["ocr_enabled"] is False


def test_ingest_requires_token(client) -> None:
    resp = client.post(
        "/api/v1/email/ingest",
        json={"subject": "hi", "body_text": "hello"},
    )
    assert resp.status_code == 401


def test_email_ingest_end_to_end(client, auth_headers) -> None:
    resp = client.post(
        "/api/v1/email/ingest",
        headers=auth_headers,
        json={
            "subject": "Fatura 2026/0042",
            "from": "fornecedor@example.pt",
            "body_text": "Segue em anexo a fatura referente ao mes de junho.",
            "enrich": False,
        },
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    # Background task runs in the TestClient thread pool; poll briefly.
    document = None
    for _ in range(20):
        view = client.get(f"/api/v1/jobs/{job_id}").json()
        if view["status"] in {"succeeded", "failed"}:
            assert view["status"] == "succeeded", view.get("error")
            document = view["document"]
            break
        time.sleep(0.05)

    assert document is not None
    assert document["kind"] == "email"
    assert document["method"] == "native"
    assert "Fatura 2026/0042" in document["markdown"]


def test_job_not_found(client) -> None:
    assert client.get("/api/v1/jobs/does-not-exist").status_code == 404


def _build_inner_eml() -> str:
    """A small RFC822 message, base64-encoded, to attach to the outer email."""
    import base64
    from email.message import EmailMessage

    inner = EmailMessage()
    inner["Subject"] = "Anexo interno"
    inner["From"] = "interno@example.pt"
    inner.set_content("Conteudo do email anexado.")
    return base64.b64encode(inner.as_bytes()).decode()


def test_email_attachment_is_recursed(client, auth_headers) -> None:
    resp = client.post(
        "/api/v1/email/ingest",
        headers=auth_headers,
        json={
            "subject": "Email com anexo",
            "from": "remetente@example.pt",
            "body_text": "Ver anexo.",
            "enrich": False,
            "attachments": [
                {
                    "filename": "inner.eml",
                    "content_type": "message/rfc822",
                    "content_base64": _build_inner_eml(),
                }
            ],
        },
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    view = None
    for _ in range(20):
        view = client.get(f"/api/v1/jobs/{job_id}").json()
        if view["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.05)

    assert view is not None
    assert view["status"] == "succeeded", view.get("error")
    # The outer email is parsed, and the attached .eml is processed as a child.
    assert len(view["attachments"]) == 1
    child = view["attachments"][0]
    assert child["document"]["kind"] == "email"
    assert "Conteudo do email anexado." in child["document"]["markdown"]
