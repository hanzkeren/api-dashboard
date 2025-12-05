-- Google Ads Manual Reporting Dashboard - Postgres schema (manual-first)
-- Guiding principle: enforce row-level scoping by client_account_id; admin bypass only.

-- Recommended extensions (enable as needed):
-- CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "citext";

-- Helper functions for RLS context (set by application per request)
CREATE SCHEMA IF NOT EXISTS app;

CREATE OR REPLACE FUNCTION app.current_role()
RETURNS text LANGUAGE sql STABLE AS $$
  SELECT current_setting('app.role', true)
$$;

CREATE OR REPLACE FUNCTION app.allowed_client_ids()
RETURNS uuid[] LANGUAGE sql STABLE AS $$
  SELECT COALESCE(
    string_to_array(current_setting('app.client_ids', true), ',')::uuid[],
    ARRAY[]::uuid[]
  )
$$;

CREATE OR REPLACE FUNCTION app.is_admin()
RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT app.current_role() = 'admin'
$$;

-- App should call (per request):
-- SELECT set_config('app.role', '<admin|client>', true);
-- SELECT set_config('app.client_ids', '<uuid,uuid>', true); -- empty for admin

CREATE TABLE org (
  id            bigserial PRIMARY KEY,
  name          text NOT NULL,
  status        text NOT NULL DEFAULT 'active',
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app_user (
  id             bigserial PRIMARY KEY,
  org_id         bigint NOT NULL REFERENCES org(id),
  role           text NOT NULL CHECK (role IN ('admin', 'client')),
  email          citext NOT NULL UNIQUE,
  password_hash  text NOT NULL,
  mfa_secret     text,
  status         text NOT NULL DEFAULT 'active',
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE client_account (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id         bigint NOT NULL REFERENCES org(id),
  name           text NOT NULL,
  time_zone      text NOT NULL DEFAULT 'UTC',
  currency       text NOT NULL DEFAULT 'USD',
  external_ref   text,
  poc            text,
  status         text NOT NULL DEFAULT 'active',
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX client_account_org_idx ON client_account (org_id);

-- Map client users to the client accounts they are allowed to see.
CREATE TABLE user_client_account (
  user_id           bigint NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  client_account_id uuid NOT NULL REFERENCES client_account(id) ON DELETE CASCADE,
  PRIMARY KEY (user_id, client_account_id)
);

CREATE TABLE campaign (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  client_account_id uuid NOT NULL REFERENCES client_account(id),
  name             text NOT NULL,
  channel          text NOT NULL DEFAULT 'search',
  objective        text,
  status           text NOT NULL DEFAULT 'active',
  external_ref     text,
  start_date       date,
  end_date         date,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX campaign_client_idx ON campaign (client_account_id);

CREATE TABLE budget_plan (
  id             bigserial PRIMARY KEY,
  campaign_id    uuid NOT NULL REFERENCES campaign(id),
  period_start   date NOT NULL,
  period_end     date NOT NULL,
  planned_amount numeric(18,2) NOT NULL,
  pacing_mode    text NOT NULL DEFAULT 'linear',
  notes          text,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT budget_plan_dates CHECK (period_end >= period_start)
);

CREATE INDEX budget_plan_campaign_idx ON budget_plan (campaign_id, period_start, period_end);

CREATE TABLE upload_batch (
  id                bigserial PRIMARY KEY,
  user_id           bigint NOT NULL REFERENCES app_user(id),
  client_account_id uuid NOT NULL REFERENCES client_account(id),
  type              text NOT NULL CHECK (type IN ('manual_form', 'csv')),
  status            text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','validated','published','failed')),
  error_log         jsonb DEFAULT '[]'::jsonb,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX upload_batch_client_idx ON upload_batch (client_account_id, status);

-- Stage rows (manual form or CSV) before publish.
CREATE TABLE upload_batch_item (
  id                bigserial PRIMARY KEY,
  batch_id          bigint NOT NULL REFERENCES upload_batch(id) ON DELETE CASCADE,
  campaign_id       uuid NOT NULL REFERENCES campaign(id),
  date              date NOT NULL,
  spend             numeric(18,2) NOT NULL DEFAULT 0,
  clicks            integer NOT NULL DEFAULT 0,
  impressions       bigint NOT NULL DEFAULT 0,
  conversions       numeric(18,4) NOT NULL DEFAULT 0,
  revenue           numeric(18,2),
  custom_metrics    jsonb DEFAULT '{}'::jsonb,
  status            text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','valid','invalid')),
  errors            jsonb DEFAULT '{}'::jsonb,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT upload_batch_item_unique UNIQUE (batch_id, campaign_id, date)
);

CREATE INDEX upload_batch_item_batch_idx ON upload_batch_item (batch_id, status);

CREATE TABLE metric_snapshot (
  id               bigserial PRIMARY KEY,
  campaign_id      uuid NOT NULL REFERENCES campaign(id),
  date             date NOT NULL,
  spend            numeric(18,2) NOT NULL DEFAULT 0,
  clicks           integer NOT NULL DEFAULT 0,
  impressions      bigint NOT NULL DEFAULT 0,
  conversions      numeric(18,4) NOT NULL DEFAULT 0,
  revenue          numeric(18,2),
  custom_metrics   jsonb DEFAULT '{}'::jsonb,
  source           text NOT NULL DEFAULT 'manual',
  batch_id         bigint REFERENCES upload_batch(id),
  created_by       bigint REFERENCES app_user(id),
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT metric_snapshot_unique UNIQUE (campaign_id, date)
);

CREATE INDEX metric_snapshot_campaign_date_idx ON metric_snapshot (campaign_id, date);

CREATE TABLE report_config (
  id                bigserial PRIMARY KEY,
  client_account_id uuid NOT NULL REFERENCES client_account(id),
  title             text NOT NULL,
  components        jsonb NOT NULL, -- blocks: kpi, trend, pacing, table, notes
  date_range        jsonb NOT NULL, -- e.g. { "type": "relative", "value": "last_30" }
  filters           jsonb NOT NULL DEFAULT '{}'::jsonb,
  visibility        text NOT NULL DEFAULT 'published',
  updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX report_config_client_idx ON report_config (client_account_id);

CREATE TABLE audit_log (
  id             bigserial PRIMARY KEY,
  user_id        bigint REFERENCES app_user(id),
  entity_type    text NOT NULL,
  entity_id      text NOT NULL,
  action         text NOT NULL,
  diff           jsonb,
  created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX audit_log_entity_idx ON audit_log (entity_type, entity_id);

-- Attach missing reference now that upload_batch exists.
ALTER TABLE metric_snapshot
  ADD CONSTRAINT metric_snapshot_batch_fk FOREIGN KEY (batch_id) REFERENCES upload_batch(id);

-- Row Level Security (RLS)
ALTER TABLE client_account ENABLE ROW LEVEL SECURITY;
ALTER TABLE campaign ENABLE ROW LEVEL SECURITY;
ALTER TABLE budget_plan ENABLE ROW LEVEL SECURITY;
ALTER TABLE metric_snapshot ENABLE ROW LEVEL SECURITY;
ALTER TABLE report_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE upload_batch ENABLE ROW LEVEL SECURITY;
ALTER TABLE upload_batch_item ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_client_account ENABLE ROW LEVEL SECURITY;

-- client_account: admin sees all; client limited to allowed_client_ids
CREATE POLICY client_account_access ON client_account
  USING (
    app.is_admin() OR id = ANY(app.allowed_client_ids())
  );

CREATE POLICY campaign_access ON campaign
  USING (
    app.is_admin() OR client_account_id = ANY(app.allowed_client_ids())
  );

CREATE POLICY budget_plan_access ON budget_plan
  USING (
    app.is_admin() OR campaign_id IN (
      SELECT id FROM campaign WHERE client_account_id = ANY(app.allowed_client_ids())
    )
  );

CREATE POLICY metric_snapshot_access ON metric_snapshot
  USING (
    app.is_admin() OR campaign_id IN (
      SELECT id FROM campaign WHERE client_account_id = ANY(app.allowed_client_ids())
    )
  );

CREATE POLICY report_config_access ON report_config
  USING (
    app.is_admin() OR client_account_id = ANY(app.allowed_client_ids())
  );

CREATE POLICY upload_batch_access ON upload_batch
  USING (
    app.is_admin() OR client_account_id = ANY(app.allowed_client_ids())
  );

CREATE POLICY upload_batch_item_access ON upload_batch_item
  USING (
    app.is_admin() OR campaign_id IN (
      SELECT id FROM campaign WHERE client_account_id = ANY(app.allowed_client_ids())
    )
  );

-- Write policies: only admins (or future elevated roles)
CREATE POLICY campaign_write_admin ON campaign
  FOR ALL
  TO PUBLIC
  USING (app.is_admin())
  WITH CHECK (app.is_admin());

CREATE POLICY budget_plan_write_admin ON budget_plan
  FOR ALL
  TO PUBLIC
  USING (app.is_admin())
  WITH CHECK (app.is_admin());

CREATE POLICY metric_snapshot_write_admin ON metric_snapshot
  FOR ALL
  TO PUBLIC
  USING (app.is_admin())
  WITH CHECK (app.is_admin());

CREATE POLICY report_config_write_admin ON report_config
  FOR ALL
  TO PUBLIC
  USING (app.is_admin())
  WITH CHECK (app.is_admin());

CREATE POLICY upload_batch_write_admin ON upload_batch
  FOR ALL
  TO PUBLIC
  USING (app.is_admin())
  WITH CHECK (app.is_admin());

CREATE POLICY upload_batch_item_write_admin ON upload_batch_item
  FOR ALL
  TO PUBLIC
  USING (app.is_admin())
  WITH CHECK (app.is_admin());

CREATE POLICY user_client_account_admin ON user_client_account
  FOR ALL
  TO PUBLIC
  USING (app.is_admin())
  WITH CHECK (app.is_admin());

-- Audit_log is append-only; admins only
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY audit_log_admin ON audit_log
  USING (app.is_admin())
  WITH CHECK (app.is_admin());

-- Utility view for client-safe metrics (example for reporting layer)
CREATE OR REPLACE VIEW client_metrics_daily AS
SELECT
  ms.date,
  ca.id AS client_account_id,
  c.id AS campaign_id,
  c.name AS campaign_name,
  ms.spend,
  ms.clicks,
  ms.impressions,
  ms.conversions,
  ms.revenue,
  ms.custom_metrics
FROM metric_snapshot ms
JOIN campaign c ON c.id = ms.campaign_id
JOIN client_account ca ON ca.id = c.client_account_id
WHERE app.is_admin() OR ca.id = ANY(app.allowed_client_ids());
