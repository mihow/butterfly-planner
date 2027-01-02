.DEFAULT_GOAL := help
.PHONY: help install-dev install-browsers lint format format-check typecheck test ci etl build-site build-site-strict serve e2e

RUN   := uv run
CLI   := $(RUN) spatial-project
PORT  ?= 8000
NODES ?=

help: ## Show this help
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

install-dev: ## Install the package with dev tools
	uv sync --extra dev

install-browsers: ## Install Playwright's Chromium (once, for e2e)
	$(RUN) playwright install chromium

lint: ## Ruff lint
	$(RUN) ruff check src tests

format: ## Ruff format
	$(RUN) ruff format src tests

format-check: ## Ruff format check
	$(RUN) ruff format --check src tests

typecheck: ## Pyright
	$(RUN) pyright

test: ## Pytest with coverage (skips e2e)
	$(RUN) pytest --cov --cov-report=term-missing

ci: lint format-check typecheck test ## Everything CI runs on Python code

etl: ## Run the pipeline (all outputs, or NODES=a,b)
	$(CLI) etl $(if $(NODES),--nodes $(NODES),)

build-site: ## Build site/ from site_src/ and data/processed/
	$(CLI) build-site

build-site-strict: ## Build site/ and fail on any validation warning
	$(CLI) build-site --strict

serve: ## Serve site/ on http://127.0.0.1:$(PORT)
	$(CLI) serve --port $(PORT)

e2e: build-site-strict ## Browser tests against a fresh strict build
	$(RUN) pytest -m e2e tests/e2e -q
