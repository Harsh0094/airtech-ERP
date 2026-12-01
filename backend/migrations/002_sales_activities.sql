-- Sales follow-up, meeting, and site visit workflow.
CREATE TABLE IF NOT EXISTS sales_activities (
    activity_id UUID PRIMARY KEY,
    enquiry_id UUID NOT NULL,
    activity_type VARCHAR(30) NOT NULL CHECK (activity_type IN ('Follow-up','Meeting','Site Visit')),
    title VARCHAR(240) NOT NULL,
    status VARCHAR(30) NOT NULL CHECK (status IN ('Scheduled','Completed','Cancelled')),
    owner_id UUID NOT NULL,
    created_by UUID NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_sales_activities_owner_schedule
    ON sales_activities(owner_id, starts_at, ends_at) WHERE status='Scheduled';
CREATE INDEX IF NOT EXISTS ix_sales_activities_enquiry
    ON sales_activities(enquiry_id, starts_at DESC);

CREATE TABLE IF NOT EXISTS sales_activity_history (
    history_id UUID PRIMARY KEY,
    activity_id UUID NOT NULL REFERENCES sales_activities(activity_id),
    action VARCHAR(40) NOT NULL,
    actor_id UUID NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    before_data JSONB NULL,
    after_data JSONB NOT NULL,
    reason TEXT NULL
);
CREATE INDEX IF NOT EXISTS ix_sales_activity_history_activity
    ON sales_activity_history(activity_id, occurred_at);
