# Requires Python 3.12 or newer, and Node 22.22.2, 24.15, 26 or newer.

PYTHON ?= python3
VENV := backend/.venv
PORT ?= 8000

.PHONY: install build start dev-backend dev-frontend test lint format

install: ## Install the exact versions the application was tested with
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --quiet --require-hashes -r backend/requirements-dev.txt
	cd frontend && npm ci

build: ## Compile the frontend
	cd frontend && npm run build

start: ## Serve the application on http://127.0.0.1:8000
	cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port $(PORT)

dev-backend: ## API with automatic reload
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-frontend: ## Interface with automatic reload, on http://localhost:5173
	cd frontend && npm run dev

test: ## Run every automated test
	cd backend && .venv/bin/python -m pytest
	cd frontend && npm run typecheck && npm test

lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd frontend && npm run lint && npm run format:check

format:
	cd backend && .venv/bin/ruff check --fix . && .venv/bin/ruff format .
	cd frontend && npm run format
