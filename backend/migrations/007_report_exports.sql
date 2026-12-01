CREATE TABLE IF NOT EXISTS sales_report_exports (
    export_id UUID PRIMARY KEY,
    report_name VARCHAR(120) NOT NULL,
    actor_id UUID NOT NULL,
    filters JSONB NOT NULL DEFAULT '{}'::jsonb,
    exported_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_sales_report_exports_actor
    ON sales_report_exports(actor_id,exported_at DESC);
