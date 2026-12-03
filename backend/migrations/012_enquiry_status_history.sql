-- Enquiry status history and Won date (docs/DESIGN_DECISIONS.md DD-002, DD-003).
-- Every enquiry status change, manual or automatic, appends one row. Rows are never updated.
-- History starts when this migration is applied. Earlier changes are not reconstructed,
-- and won_at stays NULL for enquiries that were already Won.
ALTER TABLE sales_enquiries
    ADD COLUMN IF NOT EXISTS won_at TIMESTAMPTZ NULL;

CREATE TABLE IF NOT EXISTS sales_enquiry_status_history (
    history_id UUID PRIMARY KEY,
    enquiry_id UUID NOT NULL REFERENCES sales_enquiries(enquiry_id),
    previous_status VARCHAR(80) NULL,
    new_status VARCHAR(80) NOT NULL,
    changed_by_user_id UUID NOT NULL,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reason TEXT NULL,
    source VARCHAR(60) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sales_enquiry_status_history_enquiry
    ON sales_enquiry_status_history(enquiry_id, changed_at);
