-- Phase 6d: security deposit of Rental parts.
-- Category deposit per unit (Handset 5000, Base Station 8000, Amplifier 10000, others 0),
-- an optional per-product override, the per-line snapshot on quotation items, the computed
-- part deposit with an "overridden by Sales" flag, and the audit of category changes.
-- Adds columns and one table only, so it is safe to re-run and existing rows keep their values.
-- The seed only fills categories still at 0, so a value set by Store Manager or Admin is kept.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

ALTER TABLE product_categories ADD COLUMN IF NOT EXISTS deposit_per_unit NUMERIC(14,2) NOT NULL DEFAULT 0;
ALTER TABLE products ADD COLUMN IF NOT EXISTS deposit_per_unit NUMERIC(14,2);
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS deposit_per_unit NUMERIC(14,2);
ALTER TABLE quotation_parts ADD COLUMN IF NOT EXISTS deposit_computed NUMERIC(16,2);
ALTER TABLE quotation_parts ADD COLUMN IF NOT EXISTS deposit_overridden BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE product_categories SET deposit_per_unit = 5000 WHERE name = 'Handset' AND deposit_per_unit = 0;
UPDATE product_categories SET deposit_per_unit = 8000 WHERE name = 'Base Station' AND deposit_per_unit = 0;
UPDATE product_categories SET deposit_per_unit = 10000 WHERE name = 'Amplifier' AND deposit_per_unit = 0;

-- Old and new values of every product category change (PATCH /products/categories/{id}).
CREATE TABLE IF NOT EXISTS product_category_audit (
    event_id UUID PRIMARY KEY,
    category_id UUID NOT NULL REFERENCES product_categories(category_id),
    action VARCHAR(40) NOT NULL,
    actor_id UUID NOT NULL REFERENCES users(user_id),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    before_data JSONB,
    after_data JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_product_category_audit_category ON product_category_audit (category_id, occurred_at);
