# =============================================================================
# Scriba control surface. Every common action lives here. Variables are loaded
# from .env so configuration stays in one place.
#
#   make help        list targets
#   make setup       create .env + install dev deps
#   make dev         run the API locally with reload
#   make up          bring up the full stack (api + n8n) with podman
# =============================================================================

# Load .env if present and export everything to recipes / podman.
-include .env
export

# Container engine. Podman is the default; override with ENGINE=docker.
ENGINE        ?= podman
COMPOSE       ?= $(ENGINE) compose
PYTHON        ?= python3
VENV          ?= .venv
BIN           := $(VENV)/bin
IMAGE         ?= scriba-api:local
API_PORT      ?= 8000

.DEFAULT_GOAL := help

# ---- meta -------------------------------------------------------------------
.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ---- local environment ------------------------------------------------------
.PHONY: env
env: ## Create .env from the example if it does not exist
	@test -f .env || (cp .env.example .env && echo "Created .env (edit secrets before running).")

$(VENV): pyproject.toml
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip

.PHONY: install
install: $(VENV) ## Install core + dev + llm deps into the venv
	$(BIN)/pip install -e ".[dev,llm]"

.PHONY: install-ml
install-ml: $(VENV) ## Add the heavy extraction/OCR stack (docling, paddleocr-vl)
	$(BIN)/pip install -e ".[ml]"

.PHONY: setup
setup: env install ## One-shot: .env + dev install
	@echo "Setup complete. Run 'make dev'."

# ---- run --------------------------------------------------------------------
.PHONY: dev
dev: ## Run the API locally with autoreload
	$(BIN)/uvicorn scriba.main:app --reload \
		--host $(SCRIBA_API_HOST) --port $(SCRIBA_API_PORT) --app-dir src

.PHONY: run
run: ## Run the API locally without reload (production-style)
	$(BIN)/uvicorn scriba.main:app \
		--host $(SCRIBA_API_HOST) --port $(SCRIBA_API_PORT) --app-dir src --workers 2

# ---- quality ----------------------------------------------------------------
.PHONY: test
test: ## Run the test suite
	$(BIN)/pytest -q

.PHONY: lint
lint: ## Lint with ruff
	$(BIN)/ruff check src tests

.PHONY: fmt
fmt: ## Auto-format + fix with ruff
	$(BIN)/ruff format src tests
	$(BIN)/ruff check --fix src tests

.PHONY: typecheck
typecheck: ## Static type-check with mypy
	$(BIN)/mypy

.PHONY: check
check: lint typecheck test ## Run all quality gates

# ---- containers (podman) ----------------------------------------------------
.PHONY: build
build: ## Build the API image (core only). Use ML=true for the full stack.
	$(ENGINE) build -t $(IMAGE) --build-arg INSTALL_ML=$(if $(ML),true,false) -f Containerfile .

.PHONY: up
up: env ## Start the full stack (api + n8n) detached
	$(COMPOSE) up -d --build

.PHONY: down
down: ## Stop the stack
	$(COMPOSE) down

.PHONY: logs
logs: ## Tail stack logs
	$(COMPOSE) logs -f

.PHONY: ps
ps: ## Show stack status
	$(COMPOSE) ps

.PHONY: n8n-import
n8n-import: ## Import the email-ingest workflow into the running n8n container
	$(ENGINE) exec n8n n8n import:workflow --input=/workflows/email-ingest.json
	@echo "Workflow imported. Open http://localhost:$(N8N_PORT) to activate it."

# ---- housekeeping -----------------------------------------------------------
.PHONY: smoke
smoke: ## Hit the local health endpoint
	@curl -fsS http://localhost:$(SCRIBA_API_PORT)/health && echo "  OK"

.PHONY: clean
clean: ## Remove venv, caches and build artifacts
	rm -rf $(VENV) .pytest_cache .ruff_cache .mypy_cache dist build
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
