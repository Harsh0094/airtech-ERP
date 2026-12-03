-- Phase 5a (DD-014): HSN / SAC codes on the product master, mobile and tel on users,
-- and the quotation sender snapshot printed in the closing block.
-- Adds nullable columns only, so it is safe to re-run and existing rows are untouched.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

ALTER TABLE products ADD COLUMN IF NOT EXISTS hsn_code VARCHAR(20);
ALTER TABLE products ADD COLUMN IF NOT EXISTS sac_code VARCHAR(20);

ALTER TABLE users ADD COLUMN IF NOT EXISTS mobile VARCHAR(40);
ALTER TABLE users ADD COLUMN IF NOT EXISTS tel VARCHAR(80);

ALTER TABLE quotations ADD COLUMN IF NOT EXISTS sender_name VARCHAR(150);
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS sender_mobile VARCHAR(40);
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS sender_tel VARCHAR(80);

-- Old and new contact values for every change made through PATCH /auth/me or /auth/users/{id}.
CREATE TABLE IF NOT EXISTS user_profile_audit (
    event_id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(user_id),
    actor_id UUID NOT NULL REFERENCES users(user_id),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    before_data JSONB,
    after_data JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_user_profile_audit_user ON user_profile_audit (user_id, occurred_at);
