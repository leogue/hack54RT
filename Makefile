.PHONY: db back back-pi front install

install:
	cd backend && uv sync
	cd frontend && npm install

db:
	docker compose up -d db

back:
	cd backend && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Sur le Raspberry Pi : capture réelle (root pour le mode monitor)
back-pi:
	cd backend && uv sync --extra capture && sudo -E .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000

front:
	cd frontend && npm run dev
