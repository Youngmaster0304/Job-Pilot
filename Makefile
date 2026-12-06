.PHONY: db schema ingest embed api test eval up down logs

db:
	docker compose up -d db

schema:
	python scripts/db_check.py

boards:
	python scripts/validate_boards.py --write

ingest:
	python -m app.ingestion.run --source all

embed:
	python -m app.embeddings

api:
	uvicorn app.api.main:app --reload --port 8000

test:
	pytest -q

integration:
	JOBPILOT_INTEGRATION=1 pytest tests/test_integration_db.py -v

golden:
	python -m eval.generate_golden --jobs 120 --max-queries 60

eval:
	python -m eval.run_retrieval_eval

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f api
