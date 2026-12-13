.PHONY: help sync test lint format schema check-terms check

help:  ## Show targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

sync:  ## Install dependencies
	uv sync

test:  ## Run tests
	uv run pytest

lint:  ## Lint and check formatting
	uv run ruff check .
	uv run ruff format --check .

format:  ## Auto-fix lint and formatting
	uv run ruff check --fix .
	uv run ruff format .

schema:  ## Export JSON Schemas to schemas/
	uv run python -m payroll_triage.schemas

check-terms:  ## Scan the repo for forbidden terms (denylist from env or .forbidden-terms)
	uv run python -m payroll_triage.check_terms

check: lint test check-terms  ## Everything CI runs

.PHONY: eval eval-ci api demo
SYSTEM ?= rules
PROFILE ?= local
eval:  ## Score dev, e.g. make eval SYSTEM=tfidf
	OPENBLAS_NUM_THREADS=1 uv run python -m payroll_triage.evaluation --system $(SYSTEM) --profile $(PROFILE)

eval-ci:  ## Offline regression checks
	OPENBLAS_NUM_THREADS=1 uv run python -m payroll_triage.evaluation --check

api:  ## Run the local REST API
	uv run uvicorn payroll_triage.api:app

demo:  ## Start local API and Streamlit together
	uv run python -m payroll_triage.demo
