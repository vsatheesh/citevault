PORT ?= 8420

.PHONY: setup dev backend frontend build serve test test-cli

setup:
	uv sync
	cd frontend && npm install

backend:
	.venv/bin/uvicorn citevault.web.app:app --reload --host 127.0.0.1 --port $(PORT)

frontend:
	cd frontend && VITE_API_PORT=$(PORT) npm run dev

dev:
	@echo "Starting unified CiteVault API (http://127.0.0.1:$(PORT)) and frontend (http://127.0.0.1:5173)..."
	@trap 'kill 0' INT TERM; \
	(.venv/bin/uvicorn citevault.web.app:app --reload --host 127.0.0.1 --port $(PORT)) & \
	(cd frontend && VITE_API_PORT=$(PORT) npm run dev) & \
	wait

build:
	cd frontend && npm run build

serve: build
	@echo "Serving unified CiteVault at http://127.0.0.1:$(PORT)"
	.venv/bin/uvicorn citevault.web.app:app --host 127.0.0.1 --port $(PORT)

test-cli:
	.venv/bin/ruff check src tests
	.venv/bin/pytest -v

test:
	.venv/bin/ruff check src tests
	.venv/bin/pytest -v
	cd frontend && npm run test -- --run && npx tsc --noEmit
