-- Airtech ERP sales order workflow (PostgreSQL)
-- Apply once before enabling the /api/v1/orders endpoints.
CREATE SEQUENCE IF NOT EXISTS sales_sor_number_seq START WITH 1;

CREATE TABLE IF NOT EXISTS sales_order_records (
    record_id UUID PRIMARY KEY,
    record_type VARCHAR(40) NOT NULL CHECK (record_type IN ('purchase_document','sor','change_request')),
    status VARCHAR(60) NOT NULL,
    parent_id UUID NULL REFERENCES sales_order_records(record_id),
    payload JSONB NOT NULL,
    created_by UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_sales_order_records_type_status
    ON sales_order_records(record_type, status, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_sales_order_records_parent
    ON sales_order_records(parent_id);
CREATE INDEX IF NOT EXISTS ix_sales_order_records_enquiry
    ON sales_order_records((payload->>'enquiry_id'));

CREATE TABLE IF NOT EXISTS sales_order_audit (
    event_id UUID PRIMARY KEY,
    record_id UUID NOT NULL REFERENCES sales_order_records(record_id),
    record_type VARCHAR(40) NOT NULL,
    action VARCHAR(80) NOT NULL,
    actor_id UUID NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    before_data JSONB NULL,
    after_data JSONB NOT NULL,
    reason TEXT NULL
);
CREATE INDEX IF NOT EXISTS ix_sales_order_audit_record
    ON sales_order_audit(record_id, occurred_at);
