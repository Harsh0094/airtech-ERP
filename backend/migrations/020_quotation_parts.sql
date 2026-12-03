-- Phase 5b (DD-014): multi-part quotations (Part A, Part B, ...).
-- Each part has its own sale type, title, items, totals, terms snapshot, note and scope.
-- Adds a table and nullable / defaulted columns only. Existing quotations are backfilled
-- with one part copied from their header (part_id = quotation_id, so a re-run inserts
-- nothing), and their items are linked to it. Header values are never changed.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

CREATE TABLE IF NOT EXISTS quotation_parts (
    part_id UUID PRIMARY KEY,
    quotation_id UUID NOT NULL REFERENCES quotations(quotation_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    category VARCHAR(120) NOT NULL,
    title TEXT NULL,
    show_tax BOOLEAN NOT NULL DEFAULT TRUE,
    note TEXT NULL,
    groups JSONB NOT NULL DEFAULT '[]'::jsonb,
    tax_percent NUMERIC(7,3) NOT NULL DEFAULT 18,
    freight NUMERIC(16,2) NOT NULL DEFAULT 0,
    security_deposit NUMERIC(16,2) NOT NULL DEFAULT 0,
    subtotal NUMERIC(16,2) NOT NULL DEFAULT 0,
    taxable_amount NUMERIC(16,2) NOT NULL DEFAULT 0,
    tax_amount NUMERIC(16,2) NOT NULL DEFAULT 0,
    total_basic_amount NUMERIC(16,2) NOT NULL DEFAULT 0,
    total_amount NUMERIC(16,2) NOT NULL DEFAULT 0,
    terms_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    payment_terms TEXT NULL,
    billing_terms TEXT NULL,
    master_terms_snapshot JSONB NULL,
    scope_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    scope_subtitle VARCHAR NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_quotation_parts_position ON quotation_parts (quotation_id, position);

ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS part_id UUID NULL;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS group_no INTEGER NOT NULL DEFAULT 1;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS hsn_code VARCHAR(20) NULL;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS sac_code VARCHAR(20) NULL;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS remark TEXT NULL;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS locations_title VARCHAR(200) NULL;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS locations JSONB NOT NULL DEFAULT '[]'::jsonb;
CREATE INDEX IF NOT EXISTS ix_quotation_items_part ON quotation_items (part_id);

-- Backfill: one part per existing quotation, copied from its header as stored.
INSERT INTO quotation_parts (
    part_id, quotation_id, position, category, title, show_tax, note, groups,
    tax_percent, freight, security_deposit, subtotal, taxable_amount, tax_amount,
    total_basic_amount, total_amount, terms_json, payment_terms, billing_terms,
    master_terms_snapshot, scope_json, scope_subtitle, created_at)
SELECT q.quotation_id, q.quotation_id, 1, q.category, NULL, TRUE, NULL, '[]'::jsonb,
    q.tax_percent, q.freight, q.security_deposit, q.subtotal, q.taxable_amount, q.tax_amount,
    COALESCE(NULLIF(q.total_basic_amount, 0), q.taxable_amount + q.security_deposit), q.total_amount,
    COALESCE(q.terms_json, '[]'::jsonb), q.payment_terms, q.billing_terms,
    q.master_terms_snapshot, COALESCE(q.scope_json, '[]'::jsonb), q.scope_subtitle, q.created_at
FROM quotations q
WHERE NOT EXISTS (SELECT 1 FROM quotation_parts p WHERE p.quotation_id = q.quotation_id);

UPDATE quotation_items i SET part_id = i.quotation_id
WHERE i.part_id IS NULL
  AND EXISTS (SELECT 1 FROM quotation_parts p WHERE p.part_id = i.quotation_id);
