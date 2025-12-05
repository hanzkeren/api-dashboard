.PHONY: dev db seed down

dev:
	docker compose up api

db:
	docker compose up db

seed:
	docker compose run --rm \
		-e DATABASE_URL=postgresql://postgres:Ihan@12345@db.bxepsegylaxxjqatrbyh.supabase.co:5432/postgres \
		api python scripts/seed_dev.py

down:
	docker compose down
