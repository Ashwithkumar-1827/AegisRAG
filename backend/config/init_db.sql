-- ==============================================================================
-- Enterprise Hybrid Agentic RAG — PostgreSQL 15 Schema, Partitioning & Seed Data
-- ==============================================================================
-- Design Highlights:
--   1. Declarative RANGE partitioning on `invoices(created_at)` for analytical scale
--   2. Targeted B-Tree indexes on high-selectivity filter/join columns
--   3. Least-privilege `readonly_agent` role for Zero-Trust CQRS isolation
-- ==============================================================================

-- 1. Customers Table
CREATE TABLE IF NOT EXISTS customers (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(255) NOT NULL UNIQUE,
    segment         VARCHAR(50)  NOT NULL CHECK (segment IN ('enterprise', 'growth', 'starter')),
    industry        VARCHAR(100) NOT NULL,
    account_manager VARCHAR(120) NOT NULL,
    billing_email   VARCHAR(255) NOT NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_customers_name    ON customers (name);
CREATE INDEX IF NOT EXISTS idx_customers_segment ON customers (segment);

-- 2. Subscriptions Table
CREATE TABLE IF NOT EXISTS subscriptions (
    id              SERIAL PRIMARY KEY,
    customer_id     INT            NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    plan_name       VARCHAR(100)   NOT NULL,
    tier            VARCHAR(50)    NOT NULL CHECK (tier IN ('tier-1', 'tier-2', 'tier-3')),
    monthly_fee_usd NUMERIC(12, 2) NOT NULL,
    sla_uptime_pct  NUMERIC(5, 2)  NOT NULL,
    status          VARCHAR(50)    NOT NULL CHECK (status IN ('active', 'past_due', 'suspended', 'cancelled')),
    started_at      TIMESTAMPTZ    NOT NULL,
    renews_at       TIMESTAMPTZ    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_subscriptions_tier        ON subscriptions (tier);
CREATE INDEX IF NOT EXISTS idx_subscriptions_customer_id ON subscriptions (customer_id);

-- 3. Invoices Table (Declaratively Partitioned by created_at)
-- Note: In PostgreSQL, PRIMARY KEY constraints on partitioned tables MUST include
-- the partition key (`created_at`).
CREATE TABLE IF NOT EXISTS invoices (
    id              BIGINT GENERATED ALWAYS AS IDENTITY,
    customer_id     INT            NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    invoice_number  VARCHAR(50)    NOT NULL,
    amount_usd      NUMERIC(12, 2) NOT NULL,
    status          VARCHAR(32)    NOT NULL CHECK (status IN ('paid', 'overdue', 'pending', 'disputed')),
    due_date        DATE           NOT NULL,
    paid_at         TIMESTAMPTZ,
    created_at      TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

CREATE TABLE IF NOT EXISTS invoices_2024 PARTITION OF invoices
    FOR VALUES FROM ('2024-01-01 00:00:00+00') TO ('2025-01-01 00:00:00+00');

CREATE TABLE IF NOT EXISTS invoices_2025 PARTITION OF invoices
    FOR VALUES FROM ('2025-01-01 00:00:00+00') TO ('2026-01-01 00:00:00+00');

CREATE TABLE IF NOT EXISTS invoices_2026 PARTITION OF invoices
    FOR VALUES FROM ('2026-01-01 00:00:00+00') TO ('2027-01-01 00:00:00+00');

CREATE TABLE IF NOT EXISTS invoices_default PARTITION OF invoices DEFAULT;

CREATE INDEX IF NOT EXISTS idx_invoices_customer_id ON invoices (customer_id);
CREATE INDEX IF NOT EXISTS idx_invoices_status      ON invoices (status);

-- 4. SLA Incidents Table (Tracks service outages per customer for Hybrid SLA checks)
CREATE TABLE IF NOT EXISTS sla_incidents (
    id               SERIAL PRIMARY KEY,
    customer_id      INT          NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    severity         VARCHAR(20)  NOT NULL CHECK (severity IN ('sev-1', 'sev-2', 'sev-3')),
    service_name     VARCHAR(100) NOT NULL,
    downtime_minutes INT          NOT NULL,
    occurred_at      TIMESTAMPTZ  NOT NULL,
    resolved_at      TIMESTAMPTZ,
    root_cause       TEXT         NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sla_incidents_customer_id ON sla_incidents (customer_id);
CREATE INDEX IF NOT EXISTS idx_sla_incidents_severity    ON sla_incidents (severity);

-- ==============================================================================
-- Seed Data (Idempotent insertion for clean re-runs)
-- ==============================================================================
INSERT INTO customers (id, name, segment, industry, account_manager, billing_email, created_at)
VALUES
    (1, 'Acme Corp',         'enterprise', 'Manufacturing',    'Elena Rostova',  'ap@acmecorp.example.com',      '2024-03-15 10:00:00+00'),
    (2, 'Globex Industries', 'enterprise', 'Logistics',        'Marcus Vance',   'billing@globex.example.com',   '2024-06-01 09:30:00+00'),
    (3, 'Initech Solutions', 'enterprise', 'FinTech',          'Elena Rostova',  'finance@initech.example.com',  '2024-11-12 14:15:00+00'),
    (4, 'Stark Logistics',   'enterprise', 'Defense & Aero',   'Priya Nair',     'ap@starklog.example.com',      '2025-01-20 08:00:00+00'),
    (5, 'Wayne Analytics',   'enterprise', 'Cybersecurity',    'Marcus Vance',   'billing@wayne.example.com',    '2025-04-05 11:45:00+00'),
    (6, 'Umbrella Cloud',    'growth',     'BioTech',          'Jordan Lee',     'accounts@umbrella.example.com','2025-07-19 16:00:00+00'),
    (7, 'Cyberdyne Systems', 'growth',     'Robotics',         'Priya Nair',     'payables@cyberdyne.example.com','2025-09-01 12:00:00+00'),
    (8, 'Soylent Corp',      'starter',    'Consumer Goods',   'Jordan Lee',     'billing@soylent.example.com',  '2026-01-10 10:00:00+00')
ON CONFLICT (id) DO NOTHING;

SELECT setval(pg_get_serial_sequence('customers', 'id'), COALESCE(MAX(id), 1)) FROM customers;

INSERT INTO subscriptions (id, customer_id, plan_name, tier, monthly_fee_usd, sla_uptime_pct, status, started_at, renews_at)
VALUES
    (1, 1, 'Enterprise Platinum', 'tier-1', 12500.00, 99.99, 'past_due', '2025-01-01 00:00:00+00', '2027-01-01 00:00:00+00'),
    (2, 2, 'Enterprise Platinum', 'tier-1', 18000.00, 99.99, 'past_due', '2024-06-01 00:00:00+00', '2026-12-31 00:00:00+00'),
    (3, 3, 'Enterprise Core',     'tier-1',  9500.00, 99.95, 'past_due', '2025-03-01 00:00:00+00', '2027-03-01 00:00:00+00'),
    (4, 4, 'Enterprise Platinum', 'tier-1', 22000.00, 99.99, 'active',   '2025-02-01 00:00:00+00', '2027-02-01 00:00:00+00'),
    (5, 5, 'Enterprise Core',     'tier-2',  7500.00, 99.90, 'active',   '2025-04-05 00:00:00+00', '2027-04-05 00:00:00+00'),
    (6, 6, 'Growth Pro',          'tier-2',  3200.00, 99.50, 'past_due', '2025-07-19 00:00:00+00', '2026-12-19 00:00:00+00'),
    (7, 7, 'Growth Pro',          'tier-2',  2800.00, 99.50, 'active',   '2025-09-01 00:00:00+00', '2027-09-01 00:00:00+00'),
    (8, 8, 'Starter Standard',    'tier-3',   499.00, 99.00, 'active',   '2026-01-10 00:00:00+00', '2027-01-10 00:00:00+00')
ON CONFLICT (id) DO NOTHING;

SELECT setval(pg_get_serial_sequence('subscriptions', 'id'), COALESCE(MAX(id), 1)) FROM subscriptions;

-- Seed invoices only if table is empty (since id is GENERATED ALWAYS AS IDENTITY)
INSERT INTO invoices (customer_id, invoice_number, amount_usd, status, due_date, paid_at, created_at)
SELECT * FROM (
    VALUES
        -- Acme Corp: 1 paid in 2025, 1 large overdue ($12,500) in 2026
        (1, 'INV-2025-1001', 12500.00, 'paid',    DATE '2025-11-15', TIMESTAMPTZ '2025-11-10 14:20:00+00', TIMESTAMPTZ '2025-10-15 09:00:00+00'),
        (1, 'INV-2026-1042', 12500.00, 'overdue', DATE '2026-10-15', NULL,                               TIMESTAMPTZ '2026-09-15 09:00:00+00'),
        -- Globex Industries: 2 overdue invoices ($18,000 + $14,200)
        (2, 'INV-2026-2011', 18000.00, 'overdue', DATE '2026-09-30', NULL,                               TIMESTAMPTZ '2026-09-01 08:00:00+00'),
        (2, 'INV-2026-2058', 14200.00, 'overdue', DATE '2026-11-01', NULL,                               TIMESTAMPTZ '2026-10-01 08:00:00+00'),
        -- Initech Solutions: 1 overdue invoice ($15,400)
        (3, 'INV-2026-3004', 15400.00, 'overdue', DATE '2026-10-20', NULL,                               TIMESTAMPTZ '2026-09-20 10:30:00+00'),
        -- Stark Logistics: all paid ($22,000)
        (4, 'INV-2026-4009', 22000.00, 'paid',    DATE '2026-11-15', TIMESTAMPTZ '2026-11-12 16:05:00+00', TIMESTAMPTZ '2026-10-15 08:00:00+00'),
        -- Wayne Analytics: 1 small overdue ($6,800 — under $10k threshold)
        (5, 'INV-2026-5012',  6800.00, 'overdue', DATE '2026-11-25', NULL,                               TIMESTAMPTZ '2026-10-25 11:00:00+00'),
        -- Umbrella Cloud (growth): overdue ($11,200 — growth segment, not enterprise)
        (6, 'INV-2026-6003', 11200.00, 'overdue', DATE '2026-10-10', NULL,                               TIMESTAMPTZ '2026-09-10 12:00:00+00'),
        -- Cyberdyne Systems: pending ($2,800)
        (7, 'INV-2026-7007',  2800.00, 'pending', DATE '2026-12-20', NULL,                               TIMESTAMPTZ '2026-11-20 09:00:00+00'),
        -- Soylent Corp: paid ($499)
        (8, 'INV-2026-8002',   499.00, 'paid',    DATE '2026-11-30', TIMESTAMPTZ '2026-11-28 10:00:00+00', TIMESTAMPTZ '2026-11-01 09:00:00+00')
) AS seed(customer_id, invoice_number, amount_usd, status, due_date, paid_at, created_at)
WHERE NOT EXISTS (SELECT 1 FROM invoices LIMIT 1);

INSERT INTO sla_incidents (id, customer_id, severity, service_name, downtime_minutes, occurred_at, resolved_at, root_cause)
VALUES
    (1, 1, 'sev-1', 'Vector Inference Gateway', 95,  '2026-11-18 03:15:00+00', '2026-11-18 04:50:00+00', 'Regional Redis failover saturation during burst traffic'),
    (2, 4, 'sev-1', 'Vector Inference Gateway', 72,  '2026-11-18 03:15:00+00', '2026-11-18 04:27:00+00', 'Regional Redis failover saturation during burst traffic'),
    (3, 5, 'sev-2', 'Analytics Query Engine',   35,  '2026-10-22 14:00:00+00', '2026-10-22 14:35:00+00', 'Read-replica connection spike resolved by PgBouncer pool tuning')
ON CONFLICT (id) DO NOTHING;

SELECT setval(pg_get_serial_sequence('sla_incidents', 'id'), COALESCE(MAX(id), 1)) FROM sla_incidents;

-- ==============================================================================
-- Least-Privilege Read-Only Role (`readonly_agent`)
-- ==============================================================================
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'readonly_agent') THEN
        CREATE ROLE readonly_agent WITH LOGIN PASSWORD 'readonly_agent_password';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE enterprise_rag TO readonly_agent;
GRANT USAGE ON SCHEMA public TO readonly_agent;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO readonly_agent;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO readonly_agent;
REVOKE CREATE ON SCHEMA public FROM readonly_agent;
