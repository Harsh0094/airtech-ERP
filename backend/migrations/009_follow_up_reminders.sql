CREATE TABLE IF NOT EXISTS reminder_dispatches (
    dispatch_id UUID PRIMARY KEY,
    user_id UUID NOT NULL,
    entity_type VARCHAR(30) NOT NULL,
    entity_id UUID NOT NULL,
    reminder_date DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id,entity_type,entity_id,reminder_date)
);
CREATE INDEX IF NOT EXISTS ix_reminder_dispatches_date
    ON reminder_dispatches(reminder_date,entity_type);
