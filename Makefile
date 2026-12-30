.PHONY: up down logs migrate test lint typecheck frontend-build bench

up:
	docker compose up --build -d

down:
	docker compose down -v

logs:
	docker compose logs -f api worker-1 worker-2

migrate:
	cd backend && alembic upgrade head

test:
	cd backend && pytest -v

lint:
	cd backend && ruff check app tests

typecheck:
	cd backend && mypy app

frontend-build:
	cd frontend && npm install && npm run build

bench:
	./benchmarks/run_benchmark.sh
