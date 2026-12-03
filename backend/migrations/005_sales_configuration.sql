CREATE TABLE IF NOT EXISTS sales_configuration (
    config_key VARCHAR(120) PRIMARY KEY,
    value JSONB NOT NULL,
    effective_at TIMESTAMPTZ NULL,
    updated_by UUID NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sales_configuration_audit (
    event_id UUID PRIMARY KEY,
    config_key VARCHAR(120) NOT NULL,
    actor_id UUID NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    before_data JSONB NULL,
    after_data JSONB NOT NULL,
    reason TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sales_configuration_audit_key
    ON sales_configuration_audit(config_key,occurred_at);
