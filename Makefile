.PHONY: install db test lint format run migrate up down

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

format:
	$(BIN)/ruff check --fix .
	$(BIN)/ruff format .

migrate: db
	$(BIN)/alembic upgrade head

run: migrate
	LOG_FORMAT=text $(BIN)/uvicorn app.main:app --reload --port 8080

up:
	docker compose up --build -d

down:
	docker compose down
