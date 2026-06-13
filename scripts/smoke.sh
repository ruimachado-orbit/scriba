#!/usr/bin/env bash
# Quick manual exercise of the API. Reads token from .env.
set -euo pipefail

API="${1:-http://localhost:8000}"
TOKEN="$(grep -E '^SCRIBA_INGEST_TOKEN=' .env | cut -d= -f2-)"

echo "== health =="
curl -fsS "$API/health" | python3 -m json.tool

echo "== queue an email =="
RESP="$(curl -fsS -X POST "$API/api/v1/email/ingest" \
  -H "X-Ingest-Token: $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"subject":"Teste","from":"a@b.pt","body_text":"Corpo do email de teste.","enrich":false}')"
echo "$RESP" | python3 -m json.tool
JOB="$(echo "$RESP" | python3 -c 'import sys,json;print(json.load(sys.stdin)["job_id"])')"

echo "== poll job $JOB =="
sleep 1
curl -fsS "$API/api/v1/jobs/$JOB" | python3 -m json.tool
