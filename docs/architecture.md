# Google Ads Manual Reporting Dashboard – Architecture

## Goals
- Two-portal experience: **Admin** (full control, data entry, staging/publish) and **Client** (read-only, curated reports).
- Manual-first ingestion (forms + CSV) with a clean upgrade path to API/ETL later.
- Strong separation of data by `client_account_id` with enforced authorization and auditability.
- Stable reporting layer with caching/exports; changes to ingestion should not disrupt client access.

## Roles & Access
- **Roles**: `admin`, `client`.
- **Auth**: email + password, optional MFA; short-lived session/JWT backed by a server-side session store.
- **Authorization**: RBAC + row-level scoping on `client_account_id`. Clients cannot write; admins scoped to their org.
- **RLS**: Postgres RLS policies keyed on `client_account_id`; bypass allowed only for admins.
- **Audit**: Every write captured in `audit_log` with user, action, diff; upload batches keep error logs.

## Data Model (manual-friendly, API-ready)
- `user` (id, org_id, role, email, password_hash, mfa_secret, status, created_at, updated_at)
- `client_account` (id, org_id, name, time_zone, currency, external_ref, poc, status)
- `campaign` (id, client_account_id, name, channel, objective, status, external_ref, start_date, end_date)
- `budget_plan` (id, campaign_id, period_start, period_end, planned_amount, pacing_mode, notes)
- `metric_snapshot` (id, campaign_id, date, spend, clicks, impressions, conversions, revenue, custom_metrics JSONB, source, batch_id, created_by, created_at)
- `report_config` (id, client_account_id, title, components JSONB, date_range, filters, visibility, updated_at)
- `upload_batch` (id, user_id, client_account_id, type [manual_form|csv], status [draft|validated|published|failed], error_log JSONB, created_at)
- `audit_log` (id, user_id, entity_type, entity_id, action, diff JSONB, created_at)

### Notes
- Use `(campaign_id, date)` unique index on `metric_snapshot` for idempotent upserts.
- `custom_metrics` JSONB supports CPL/ROAS/etc. without schema churn.
- `components` in `report_config` defines blocks (KPIs, charts, tables, pacing bars, notes).

## Key Flows
### Auth
1) User logs in → session token issued.
2) Middleware extracts user + role; all queries receive `client_account_id` scope.

### Admin – Manual Data Entry (Form)
1) Select client + campaign + date.
2) Enter spend/clicks/impressions/conversions/revenue + custom metrics.
3) Validation: required fields, numeric ranges, date within campaign window, currency consistency, duplicate-date check.
4) Save as draft (`upload_batch` draft) → preview diff vs existing → publish commits to `metric_snapshot`.

### Admin – CSV Upload
1) Upload CSV → stored in `upload_batch` with `status=draft`.
2) Parse to staging, row-level validation; collect errors per row.
3) Admin reviews inline errors, fixes, re-validates.
4) On publish, upsert into `metric_snapshot`, attach `batch_id`, write audit log, bust cache for affected reports.

### Report Publish & Client View
1) Admin configures `report_config` per client (components, date ranges, filters, notes).
2) Publishing marks a version visible to client; caches warm on publish.
3) Client logs in → sees only their `report_config` + scoped metrics. Read-only UI with limited filters (date range, campaign subset).
4) Exports: server-rendered PDF/CSV queued to avoid blocking.

## API Surface (REST example)
- `POST /auth/login` → token
- `GET /me` → current user + org + roles
- `GET /clients` (admin) / `GET /clients/:id` (admin)
- `GET /clients/:id/campaigns` (scoped)
- `POST /clients/:id/campaigns/:cid/metrics` (admin; draft row)
- `POST /clients/:id/campaigns/:cid/metrics/import` (admin; CSV to batch)
- `POST /upload-batches/:batchId/validate` → errors
- `POST /upload-batches/:batchId/publish` → commit
- `GET /reports/:id` (scoped; client/admin)
- `POST /reports` (admin; create/update config)
- `POST /reports/:id/export` → enqueue PDF/CSV
- `GET /audit` (admin)

## UI Architecture
- **Admin**
  - Navigation: Clients → Campaigns → Metrics → Uploads → Reports → Audit.
  - Data entry grid: keyboard-friendly, bulk paste (CSV-like), inline validation badges.
  - Upload review: table of rows with error badges; filter “errors only”; publish button with summary of changes.
  - Report builder: pick components (KPI tiles, trend lines, pacing bars, breakdown tables, notes), set date range/comparisons, reorder via drag/drop, preview.
  - Publish gate: diff vs live, cache warm indicator.
- **Client**
  - Overview: KPI bar (Spend, Conversions, Revenue, ROAS, CPA), “as of” timestamp.
  - Trends: line charts (Spend, Conversions, ROAS), date range picker (admin-allowed bounds), comparison (WoW/MoM toggle).
  - Pacing: planned vs actual bars, percent to target, projected EOM.
  - Breakdown: sortable tables by campaign/ad group with export.
  - Notes: admin-authored annotations by date or campaign.

## Security & Compliance
- Enforce RLS on all tables keyed by `client_account_id`.
- API double-checks role + ownership; reject write attempts from clients.
- CSRF protection for cookie sessions; rate limits on writes; input sanitization.
- Encryption: TLS in transit, disk/column encryption at rest for secrets.
- Backups with tested restores; secret management via env/secrets manager.

### RLS context (Postgres)
- Set per-request session variables before queries:
  - `SELECT set_config('app.role', '<admin|client>', true);`
  - `SELECT set_config('app.client_ids', '<uuid,uuid>', true);` (empty for admins)
- Policies in `db/schema.sql` enforce read/write scoping; only admins can write.

## Performance & Caching
- Server-side aggregations with materialized views for common ranges (7/30/90 days).
- Cache key: `client_account_id + report_config_id + date params + version`. Bust on publish or data change.
- Background job queue for exports and heavy aggregations.

## Deployment & Environments
- Environments: dev, staging, prod. Feature flags for report components.
- Migrations: versioned (e.g., Prisma/Knex/Flyway) with backward-compatible changes preferred.
- Logging/observability: structured logs; traces around ingest/publish/export; alerts on ingestion failures.

## Future API Integration (Google Ads, etc.)
- Abstract ingestion via `IngestionSource` interface: `ManualForm`, `CSV`, future `GoogleAdsAPI`.
- Store `external_ref` on `campaign` for ID mapping; keep upsert keys deterministic.
- Swap ingestion source without changing reporting UI; same staging → validate → commit pipeline.

## Testing Strategy
- Unit: validation rules, RBAC guards, RLS policy checks.
- Integration: upload → validate → publish → report reflects; cache bust/warm flows.
- E2E (Playwright/Cypress): admin data-entry grid, CSV error handling, publish gating, client read-only navigation and exports.
- Contract tests on API DTOs; snapshot tests for report PDF/CSV renders.

## Initial Build Steps
1) Choose stack (e.g., Next.js + NestJS/FastAPI + Postgres with RLS).
2) Scaffold DB schema/migrations for entities above; seed sample clients/campaigns.
3) Implement auth + RLS; ship minimal admin data-entry form + CSV upload to staging.
4) Build report config model and a basic client read-only view with KPI + trend + pacing.
5) Add publish flow, cache warming, and export queue.
