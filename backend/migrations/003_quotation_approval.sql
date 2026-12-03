-- Separate quotation approval decisions from quotation issuance.
ALTER TABLE quotations
    ADD COLUMN IF NOT EXISTS approval_status VARCHAR(30) NOT NULL DEFAULT 'Not Submitted';
ALTER TABLE quotations
    ADD COLUMN IF NOT EXISTS approval_history JSONB NOT NULL DEFAULT '[]'::jsonb;

UPDATE quotations SET approval_status='Pending' WHERE status='Pending Approval';

CREATE INDEX IF NOT EXISTS ix_quotations_approval_status
    ON quotations(approval_status, updated_at DESC);
