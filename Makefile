.DEFAULT_GOAL := help
.PHONY: help setup start dev doctor demo format check check-backend check-frontend test \
	test-backend test-integration test-frontend audit types

BACKEND := cd backend && uv run --frozen
FRONTEND := cd frontend &&

help: ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-18s %s\n", $$1, $$2}'

setup: ## Install everything, except the language model
	./scripts/setup.sh

start: ## Start the platform on http://127.0.0.1:8400
	./scripts/start.sh

dev: ## Start it with an interface that reloads itself, on http://localhost:5180
	./scripts/dev.sh

doctor: ## Say what is ready on this computer and what is missing
	$(BACKEND) ai-factory doctor

demo: ## Build the demonstration application from the command line
	$(BACKEND) ai-factory demo

format: ## Apply the style of the project
	$(BACKEND) ruff check --fix .
	$(BACKEND) ruff format .
	$(FRONTEND) npm run format

check: check-backend check-frontend ## Style and types of everything

check-backend:
	$(BACKEND) ruff check .
	$(BACKEND) ruff format --check .
	$(BACKEND) mypy

check-frontend:
	$(FRONTEND) npm run format:check
	$(FRONTEND) npm run lint
	$(FRONTEND) npm run typecheck

test: test-backend test-frontend ## Fast tests of both halves

test-backend:
	$(BACKEND) pytest -n auto tests/unit

test-integration: ## Slow tests: sandbox, real suites and whole runs. They need macOS and setup
	$(BACKEND) pytest tests/integration

test-frontend:
	$(FRONTEND) npm test

audit: ## Known vulnerabilities of the dependencies
	$(BACKEND) pip-audit --skip-editable
	$(FRONTEND) npm audit

types: ## Write the types of the interface again after changing the API
	$(BACKEND) python ../scripts/generate_api_types.py
	$(FRONTEND) npx prettier --write src/api/types.ts
