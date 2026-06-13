# syntax=docker/dockerfile:1
# Containerfile for the Scriba API. Builds a light core image by default.
# Pass --build-arg INSTALL_ML=true (or `make build ML=true`) to bake in the
# heavy extraction/OCR stack. For GPU OCR, swap the base for an NVIDIA CUDA
# runtime image and run the container with `--device nvidia.com/gpu=all`.

FROM docker.io/library/python:3.11-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# System deps needed by some parsers (poppler for PDF, libgl for image ops).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        poppler-utils libgl1 libglib2.0-0 curl \
    && rm -rf /var/lib/apt/lists/*

# ---- dependency layer (cached) ----------------------------------------------
COPY pyproject.toml README.md ./
COPY src ./src

ARG INSTALL_ML=false
RUN pip install --upgrade pip \
    && if [ "$INSTALL_ML" = "true" ]; then \
         pip install -e ".[llm,ml]" ; \
       else \
         pip install -e ".[llm]" ; \
       fi

# Non-root runtime user.
RUN useradd --create-home --uid 10001 scriba \
    && mkdir -p /models /data && chown -R scriba:scriba /app /models /data
USER scriba

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

CMD ["uvicorn", "scriba.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
