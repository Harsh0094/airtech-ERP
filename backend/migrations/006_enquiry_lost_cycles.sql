CREATE TABLE IF NOT EXISTS sales_enquiry_lost_cycles (
    lost_cycle_id UUID PRIMARY KEY,
    enquiry_id UUID NOT NULL,
    lost_reason VARCHAR(120) NOT NULL,
    lost_reason_details TEXT NOT NULL,
    lost_remarks TEXT NOT NULL,
    lost_at TIMESTAMPTZ NOT NULL,
    lost_by_user_id UUID NOT NULL,
    reopened_at TIMESTAMPTZ NULL,
    reopened_by_user_id UUID NULL,
    reopen_reason TEXT NULL
);
CREATE INDEX IF NOT EXISTS ix_sales_enquiry_lost_cycles_enquiry
    ON sales_enquiry_lost_cycles(enquiry_id,lost_at DESC);

CREATE TABLE IF NOT EXISTS sales_enquiry_assignment_history (
    assignment_event_id UUID PRIMARY KEY,
    enquiry_id UUID NOT NULL,
    previous_owner_id UUID NULL,
    new_owner_id UUID NULL,
    assigned_by_user_id UUID NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_sales_enquiry_assignment_history_enquiry
    ON sales_enquiry_assignment_history(enquiry_id,assigned_at DESC);
