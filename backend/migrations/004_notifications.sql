CREATE TABLE IF NOT EXISTS sales_notifications (
    notification_id UUID PRIMARY KEY,
    user_id UUID NOT NULL,
    category VARCHAR(80) NOT NULL,
    title VARCHAR(240) NOT NULL,
    message TEXT NOT NULL,
    entity_type VARCHAR(60) NOT NULL,
    entity_id UUID NOT NULL,
    read_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_sales_notifications_user_inbox
    ON sales_notifications(user_id, read_at, created_at DESC);

CREATE TABLE IF NOT EXISTS notification_preferences (
    user_id UUID NOT NULL,
    category VARCHAR(80) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(user_id,category)
);
