-- Phase 3 terms engine (DD-011).
-- Reuses the legacy master_quotation_terms and quotation_term_options tables and their data.
-- Creates them only when missing and only adds columns. Nothing is dropped, renamed or rewritten.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

CREATE TABLE IF NOT EXISTS master_quotation_terms (
    term_id UUID PRIMARY KEY,
    term_name VARCHAR(200) NOT NULL,
    term_text TEXT NOT NULL,
    applicable_outright_sale BOOLEAN NOT NULL DEFAULT FALSE,
    applicable_airtime_frequency BOOLEAN NOT NULL DEFAULT FALSE,
    applicable_rental BOOLEAN NOT NULL DEFAULT FALSE,
    applicable_camc BOOLEAN NOT NULL DEFAULT FALSE,
    applicable_namc BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    display_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_master_quotation_terms_active_order
    ON master_quotation_terms (is_active, display_order);
ALTER TABLE master_quotation_terms ADD COLUMN IF NOT EXISTS created_by UUID NULL;
ALTER TABLE master_quotation_terms ADD COLUMN IF NOT EXISTS updated_by UUID NULL;

CREATE TABLE IF NOT EXISTS quotation_term_options (
    option_id UUID PRIMARY KEY,
    term_type VARCHAR(20) NOT NULL,
    term_value VARCHAR(120) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_quotation_term_options_type CHECK (term_type IN ('Payment', 'Billing'))
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_quotation_term_options_type_value
    ON quotation_term_options (term_type, term_value);
CREATE INDEX IF NOT EXISTS ix_quotation_term_options_type_active_order
    ON quotation_term_options (term_type, is_active, sort_order);
ALTER TABLE quotation_term_options ADD COLUMN IF NOT EXISTS created_by UUID NULL;
ALTER TABLE quotation_term_options ADD COLUMN IF NOT EXISTS updated_by UUID NULL;

-- Append-only history of master clause and option changes.
CREATE TABLE IF NOT EXISTS quotation_terms_audit (
    event_id UUID PRIMARY KEY,
    entity VARCHAR(20) NOT NULL,
    entity_id UUID NOT NULL,
    action VARCHAR(40) NOT NULL,
    actor_id UUID NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    before_data JSONB NULL,
    after_data JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_quotation_terms_audit_entity
    ON quotation_terms_audit (entity, entity_id, occurred_at);

-- Quotation header: chosen Billing option (payment_terms and master_terms_snapshot come from 014).
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS payment_terms TEXT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS billing_terms TEXT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS master_terms_snapshot JSONB NULL;

-- F23: field-level old/new values for draft edits.
ALTER TABLE quotation_status_history ADD COLUMN IF NOT EXISTS changes JSONB NULL;

-- Legacy DEFAULT_TERM_OPTIONS. Only missing values are added and existing rows are left as they are.
INSERT INTO quotation_term_options (option_id, term_type, term_value, is_active, sort_order)
SELECT v.option_id, v.term_type, v.term_value, TRUE, v.sort_order
FROM (VALUES
    ('b2000000-0000-4000-8000-000000000001'::uuid, 'Payment', 'Advance', 10),
    ('b2000000-0000-4000-8000-000000000002'::uuid, 'Payment', 'Within 7 days from the date of submission of bill', 20),
    ('b2000000-0000-4000-8000-000000000003'::uuid, 'Payment', 'Within 15 days from the date of submission of bill', 30),
    ('b2000000-0000-4000-8000-000000000004'::uuid, 'Payment', 'Within 30 days from the date of submission of bill', 40),
    ('b2000000-0000-4000-8000-000000000005'::uuid, 'Payment', 'Within 45 days from the date of submission of bill', 50),
    ('b2000000-0000-4000-8000-000000000006'::uuid, 'Payment', 'Within 60 days from the date of submission of bill', 60),
    ('b2000000-0000-4000-8000-000000000007'::uuid, 'Billing', 'Beginning of Month', 10),
    ('b2000000-0000-4000-8000-000000000008'::uuid, 'Billing', 'Mid of Month', 20),
    ('b2000000-0000-4000-8000-000000000009'::uuid, 'Billing', 'End of Month', 30),
    ('b2000000-0000-4000-8000-000000000010'::uuid, 'Billing', 'Beginning of Quarter', 40),
    ('b2000000-0000-4000-8000-000000000011'::uuid, 'Billing', 'Mid of Quarter', 50),
    ('b2000000-0000-4000-8000-000000000012'::uuid, 'Billing', 'End of Quarter', 60),
    ('b2000000-0000-4000-8000-000000000013'::uuid, 'Billing', 'Beginning of Half Year', 70),
    ('b2000000-0000-4000-8000-000000000014'::uuid, 'Billing', 'Beginning of Year', 80)
) AS v (option_id, term_type, term_value, sort_order)
WHERE NOT EXISTS (
    SELECT 1 FROM quotation_term_options o
    WHERE o.term_type = v.term_type AND o.term_value = v.term_value
)
  AND NOT EXISTS (SELECT 1 FROM quotation_term_options o WHERE o.option_id = v.option_id);
