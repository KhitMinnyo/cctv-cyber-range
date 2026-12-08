.PHONY: dev-api dev-web test migrate

dev-api:
	cd backend && ../.venv/bin/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

dev-web:
	cd frontend && npm run dev

test:
	cd backend && python3 -m pytest -q

migrate:
	cd backend && alembic upgrade head
