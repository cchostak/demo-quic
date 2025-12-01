SHELL := /bin/sh

.PHONY: up down backend frontend certs logs

up:
	docker-compose up --build

down:
	docker-compose down

backend:
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

frontend:
	cd frontend && npm install && npm run dev

certs:
	python backend/app/certs.py

logs:
	docker-compose logs -f
