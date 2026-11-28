PORT ?= 8420

.PHONY: setup dev backend frontend build serve test test-cli

test-cli:
	.venv/bin/pytest -v

setup:
	cd backend && uv sync
	cd frontend && npm install

backend:
	cd backend && uv run uvicorn app.main:app --reload --host 127.0.0.1 --port $(PORT)

frontend:
	cd frontend && VITE_API_PORT=$(PORT) npm run dev

dev:
	@echo "Starting CiteVault backend (http://127.0.0.1:$(PORT)) and frontend (http://127.0.0.1:5173)..."
	@trap 'kill 0' INT TERM; \
	(cd backend && uv run uvicorn app.main:app --reload --host 127.0.0.1 --port $(PORT)) & \
	(cd frontend && VITE_API_PORT=$(PORT) npm run dev) & \
	wait

build:
	cd frontend && npm run build

serve: build
	@echo "Serving CiteVault at http://127.0.0.1:$(PORT)"
	cd backend && uv run uvicorn app.main:app --host 127.0.0.1 --port $(PORT)

test:
	cd backend && uv run pytest -v
	cd frontend && npm run test -- --run && npx tsc --noEmit
