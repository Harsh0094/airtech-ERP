-- Product master (FAST_QUOTATION_BUILDER Phase 1, DD-010).
-- The real database already has products and product_categories from the old Alembic
-- schema (OLD_VS_NEW section 11). Fresh databases have neither. Everything below is
-- idempotent and only creates or adds: no drop or rename of tables, columns or data.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

-- Roles: UserRole in app/modules/auth/schemas.py, now with 'Store Manager'.
-- NOT VALID enforces the check on new and updated rows only, as in migration 013.
ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_role;
ALTER TABLE users ADD CONSTRAINT ck_users_role CHECK (role IN (
    'Admin','Sales','Sales Manager','SDE','Order / Store','Store Team','Accounts','Store Manager'
)) NOT VALID;

-- Legacy shape, created only when missing.
CREATE TABLE IF NOT EXISTS product_categories (
    category_id UUID PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    description TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'Active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    product_id UUID PRIMARY KEY,
    category_id UUID NOT NULL REFERENCES product_categories(category_id) ON DELETE RESTRICT,
    product_code VARCHAR(100) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    brand VARCHAR(100),
    model_number VARCHAR(100),
    description TEXT,
    unit VARCHAR(30) NOT NULL DEFAULT 'Nos',
    status VARCHAR(20) NOT NULL DEFAULT 'Active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- New columns for quotation auto-fill. Prices may be null (price missing).
ALTER TABLE products ADD COLUMN IF NOT EXISTS sale_price NUMERIC(12,2);
ALTER TABLE products ADD COLUMN IF NOT EXISTS rental_price NUMERIC(12,2);
ALTER TABLE products ADD COLUMN IF NOT EXISTS rental_period_unit VARCHAR(20) NOT NULL DEFAULT 'month';
ALTER TABLE products ADD COLUMN IF NOT EXISTS gst_rate NUMERIC(5,2) NOT NULL DEFAULT 18;
ALTER TABLE products ADD COLUMN IF NOT EXISTS created_by UUID;
ALTER TABLE products ADD COLUMN IF NOT EXISTS updated_by UUID;

-- Upsert key is brand + model_number, matched in code. Plain index, not unique,
-- because legacy rows in the real database may already repeat it.
CREATE INDEX IF NOT EXISTS ix_products_brand_model ON products (lower(brand), lower(model_number));
CREATE INDEX IF NOT EXISTS ix_products_category ON products (category_id);
CREATE INDEX IF NOT EXISTS ix_products_status ON products (status);

-- Append-only history of product changes.
CREATE TABLE IF NOT EXISTS product_audit (
    event_id UUID PRIMARY KEY,
    product_id UUID NOT NULL,
    action VARCHAR(40) NOT NULL,
    actor_id UUID NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    before_data JSONB NULL,
    after_data JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_product_audit_product ON product_audit (product_id, occurred_at);

-- Starter categories. Existing names are left untouched.
INSERT INTO product_categories (category_id, name) VALUES
    ('a1000000-0000-4000-8000-000000000001', 'Handset'),
    ('a1000000-0000-4000-8000-000000000002', 'Base Station'),
    ('a1000000-0000-4000-8000-000000000003', 'Amplifier'),
    ('a1000000-0000-4000-8000-000000000004', 'Repeater'),
    ('a1000000-0000-4000-8000-000000000005', 'Accessory'),
    ('a1000000-0000-4000-8000-000000000006', 'Other')
ON CONFLICT (name) DO NOTHING;
