.PHONY: up down logs ps dev test lint fmt check simulate play

up:
	docker compose up -d --wait

down:
	docker compose down

logs:
	docker compose logs -f

ps:
	docker compose ps

dev:
	cd server && uv run uvicorn game_server.main:app --reload --host 127.0.0.1 --port 8000

test:
	cd server && uv run pytest

lint:
	cd server && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests

fmt:
	cd server && uv run ruff check --fix . && uv run ruff format .

check: lint test

simulate:
	cd server && uv run python -m game_server.bot.simulate

MODE ?= bot
play:
	cd server && uv run python scripts/ws_client.py $(MODE)
