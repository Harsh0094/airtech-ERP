-- confirm_sent (quotations/service.py) records the send channel and notes.
-- Existing databases may already have these columns, so the changes are idempotent.
ALTER TABLE quotations
    ADD COLUMN IF NOT EXISTS channel VARCHAR(30);
ALTER TABLE quotations
    ADD COLUMN IF NOT EXISTS send_notes TEXT;
