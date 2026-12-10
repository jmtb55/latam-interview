.PHONY: install db test lint audit format run migrate up down

VENV ?= .venv
BIN = $(VENV)/bin

install:
	python3 -m venv $(VENV)
	$(BIN)/pip install -r requirements-dev.txt

db:
	docker compose up -d --wait db

test: db
	$(BIN)/pytest

lint:
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .
	$(BIN)/mypy

audit:
	$(BIN)/pip-audit -r requirements.txt

format:
	$(BIN)/ruff check --fix .
	$(BIN)/ruff format .

migrate: db
	$(BIN)/alembic upgrade head

# sha256 of "local-dev-key", only for local use
LOCAL_KEY_HASH = ed5a18fb8f807f996d649e379d3f35f39c543a91bdbf88c492f2ebd10d4df86c

run: migrate
	LOG_FORMAT=text API_KEY_HASHES=$(LOCAL_KEY_HASH) $(BIN)/uvicorn app.main:app --reload --port 8080

up:
	docker compose up --build -d

down:
	docker compose down
