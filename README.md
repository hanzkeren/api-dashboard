# Google Ads Manual Reporting – Starter Build

Backend/API scaffold following docs/architecture.md. FastAPI + Postgres with RLS enforcement, staging uploads, and JWT auth.

## Prereqs
- Docker + Docker Compose (or local Postgres 15+)
- Python 3.11+ if running scripts outside Docker

## Run the stack
```bash
make dev  # starts Postgres + API with reload
```
API: http://localhost:8000 (Swagger at /docs)
- Postgres exposed on host at `localhost:15432` (container still uses 5432 internally)

### Pointing at a remote Postgres (e.g., Neon)
1) Create a `.env` (or export env var) with your connection string, e.g.:
```
APP_DATABASE_URL=postgresql+psycopg://neondb_owner:npg_...@ep-...us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require
APP_JWT_SECRET=dev-secret
```
2) Apply schema to that database (one-time):
```
docker run --rm -i postgres:15 psql "$APP_DATABASE_URL" < db/schema.sql
```
3) Seed sample data into the remote DB:
```
DATABASE_URL=${APP_DATABASE_URL/postgresql+psycopg/postgresql} docker compose run --rm api python scripts/seed_dev.py
```
4) Start API pointing at remote DB:
```
APP_DATABASE_URL=... docker compose up api
```

## Seed sample data
```bash
make seed
```
Adds org, admin user, client user, sample clients/campaigns.

Creds:
- admin@example.com / admin123
- client@example.com / client123

## Local env
Copy `.env.example` to `.env` and adjust if running without Docker.

## Key endpoints
- `POST /auth/login` → bearer token (JWT)
- `GET /clients` and `GET /clients/{id}`
- `GET /clients/{clientId}/campaigns`
- `POST /clients/{clientId}/campaigns/{campaignId}/metrics` → stage manual row to `upload_batch` + `upload_batch_item`
- `POST /upload-batches/{batchId}/validate` → apply basic checks + error_log
- `POST /upload-batches/{batchId}/publish` → upsert into `metric_snapshot`
- `GET /reports/{clientId}/daily` → simple daily sums for date range

RLS context is set per-request via `app.role` and `app.client_ids` when tokens are parsed.

## Notes
- DB schema lives in `db/schema.sql` and is loaded automatically by Postgres container.
- Seed script: `scripts/seed_dev.py` (uses `DATABASE_URL`).
- JWT secret + DB URL controlled via env vars prefixed with `APP_`.
