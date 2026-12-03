CREATE TABLE IF NOT EXISTS quotation_approval_rules (
    rule_id UUID PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    priority INTEGER NOT NULL DEFAULT 100,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    minimum_amount NUMERIC(16,2) NULL,
    maximum_amount NUMERIC(16,2) NULL,
    categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    customer_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    requires_approval BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_quotation_approval_rules_enabled_priority
    ON quotation_approval_rules(enabled,priority,created_at);
