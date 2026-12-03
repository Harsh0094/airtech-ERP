-- Align databases created from a schema older than 000_core_schema.sql with the columns
-- the code uses. CREATE TABLE IF NOT EXISTS in earlier migrations skipped tables that
-- already existed, so those tables kept their old shape.
-- Only adds columns and relaxes NOT NULL. Nothing is dropped, renamed or rewritten.
-- Safe on fresh databases: every ALTER COLUMN below follows an ADD COLUMN IF NOT EXISTS
-- for the same column, so the column always exists when it is altered.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

-- 1. Columns the code writes that legacy tables lack.
-- source stays nullable here because legacy history rows have no value for it.
-- The code always writes it, and fresh databases keep NOT NULL from migration 012.
ALTER TABLE sales_enquiry_status_history ADD COLUMN IF NOT EXISTS reason TEXT NULL;
ALTER TABLE sales_enquiry_status_history ADD COLUMN IF NOT EXISTS source VARCHAR(60) NULL;
ALTER TABLE sales_enquiries ADD COLUMN IF NOT EXISTS priority VARCHAR(40) NULL;

-- 2. Legacy columns the code never writes. Each is added if missing (so old and fresh
-- databases end up with the same columns) and made nullable, so a legacy NOT NULL
-- without a default cannot block the code's inserts. Existing defaults are kept.
ALTER TABLE sales_enquiry_status_history ADD COLUMN IF NOT EXISTS changed_by_name VARCHAR(160) NULL;
ALTER TABLE sales_enquiry_status_history ALTER COLUMN changed_by_name DROP NOT NULL;
ALTER TABLE sales_enquiry_status_history ADD COLUMN IF NOT EXISTS note TEXT NULL;
ALTER TABLE sales_enquiry_status_history ALTER COLUMN note DROP NOT NULL;

ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMPTZ NULL;
ALTER TABLE users ALTER COLUMN last_login_at DROP NOT NULL;

ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS product_id UUID NULL;
ALTER TABLE quotation_items ALTER COLUMN product_id DROP NOT NULL;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS duration_unit VARCHAR NULL;
ALTER TABLE quotation_items ALTER COLUMN duration_unit DROP NOT NULL;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NULL DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE quotation_items ALTER COLUMN created_at DROP NOT NULL;

ALTER TABLE quotations ADD COLUMN IF NOT EXISTS cancellation_reason TEXT NULL;
ALTER TABLE quotations ALTER COLUMN cancellation_reason DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMPTZ NULL;
ALTER TABLE quotations ALTER COLUMN cancelled_at DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS cancelled_by_user_id UUID NULL;
ALTER TABLE quotations ALTER COLUMN cancelled_by_user_id DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS contract_start DATE NULL;
ALTER TABLE quotations ALTER COLUMN contract_start DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS contract_end DATE NULL;
ALTER TABLE quotations ALTER COLUMN contract_end DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS contract_months INTEGER NULL;
ALTER TABLE quotations ALTER COLUMN contract_months DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS delivery_terms TEXT NULL;
ALTER TABLE quotations ALTER COLUMN delivery_terms DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS frequency_details JSONB NULL;
ALTER TABLE quotations ALTER COLUMN frequency_details DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS include_terms_in_pdf BOOLEAN NULL;
ALTER TABLE quotations ALTER COLUMN include_terms_in_pdf DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS maintenance_coverage JSONB NULL;
ALTER TABLE quotations ALTER COLUMN maintenance_coverage DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS master_terms_snapshot JSONB NULL;
ALTER TABLE quotations ALTER COLUMN master_terms_snapshot DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS notes TEXT NULL;
ALTER TABLE quotations ALTER COLUMN notes DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS offer_for TEXT NULL;
ALTER TABLE quotations ALTER COLUMN offer_for DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS payment_terms TEXT NULL;
ALTER TABLE quotations ALTER COLUMN payment_terms DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS scope_clauses JSONB NULL;
ALTER TABLE quotations ALTER COLUMN scope_clauses DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS scope_subtitle VARCHAR NULL;
ALTER TABLE quotations ALTER COLUMN scope_subtitle DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS sent_to VARCHAR NULL;
ALTER TABLE quotations ALTER COLUMN sent_to DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS sent_via VARCHAR NULL;
ALTER TABLE quotations ALTER COLUMN sent_via DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS terms_and_conditions TEXT NULL;
ALTER TABLE quotations ALTER COLUMN terms_and_conditions DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS terms_template_id UUID NULL;
ALTER TABLE quotations ALTER COLUMN terms_template_id DROP NOT NULL;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS terms_template_snapshot JSONB NULL;
ALTER TABLE quotations ALTER COLUMN terms_template_snapshot DROP NOT NULL;
