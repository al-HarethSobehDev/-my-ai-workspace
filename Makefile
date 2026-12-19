.PHONY: install install-dev run dev test lint format check build clean docker

PYTHON ?= python3
VENV   ?= .venv
BIN    := $(VENV)/bin

install:
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install .

install-dev:
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -e ".[dev]"

run:
	$(BIN)/uvicorn ai_workspace.api.app:app --host 0.0.0.0 --port 8000

dev:
	$(BIN)/uvicorn ai_workspace.api.app:app --host 0.0.0.0 --port 8000 --reload

test:
	$(BIN)/pytest -q

lint:
	$(BIN)/ruff check src tests

format:
	$(BIN)/ruff check --fix src tests

check: lint test

build:
	$(BIN)/pip install build
	$(BIN)/python -m build

clean:
	rm -rf build dist *.egg-info .pytest_cache .ruff_cache
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +

docker:
	docker compose up --build
