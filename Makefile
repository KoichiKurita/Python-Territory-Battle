.PHONY: up down logs ps dev test lint fmt check simulate play client-install client-dev client-check migrate migration rebuild-ranking master master-check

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
	cd server && uv run ruff format . && uv run ruff check --fix . && uv run ruff format .

check: lint master-check test client-check

simulate:
	cd server && uv run python -m game_server.bot.simulate

MODE ?= bot
play:
	cd server && uv run python scripts/ws_client.py $(MODE)

client-install:
	cd client && npm ci

client-dev:
	cd client && npm run dev

client-check:
	cd client && npm run typecheck && npm test && npm run build

migrate:
	cd server && uv run alembic upgrade head

migration:
	cd server && uv run alembic revision --autogenerate -m "$(m)"

rebuild-ranking:
	cd server && uv run python -m game_server.ranking.rebuild

master:
	cd server && uv run python -m game_server.masterdata.build

master-check:
	cd server && uv run python -m game_server.masterdata.build --check
