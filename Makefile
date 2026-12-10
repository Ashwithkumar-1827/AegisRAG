.PHONY: up up-infra down logs ps ingest test eval loadtest db-shell

# Launch full 7-service stack
up:
	docker compose up -d --build

# Launch infrastructure services only (useful during Phase 1-3 development)
up-infra:
	docker compose up -d postgres pgbouncer redis qdrant

# Stop and remove containers
down:
	docker compose down

# Follow logs across all services
logs:
	docker compose logs -f

# Check running service health
ps:
	docker compose ps

# Seed Qdrant hybrid vector collection from backend/data/policies/
ingest:
	docker compose exec backend python scripts/ingest_knowledge.py

# Run pytest suite (SQL security guardrails & async graph tests)
test:
	docker compose exec backend pytest -v

# Run golden dataset evaluation harness
eval:
	docker compose exec backend python scripts/run_evals.py

# Run Locust concurrent read load tests
loadtest:
	docker compose exec backend locust -f scripts/load_test.py --host http://localhost:8000

# Connect to PostgreSQL through PgBouncer as the read-only agent role
db-shell:
	docker compose exec postgres psql -h pgbouncer -p 6432 -U readonly_agent -d enterprise_rag
