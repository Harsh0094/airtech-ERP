-- Phase 4 quotation letter body and attendees (DD-012).
-- Adds columns only. Existing quotations keep body_text NULL, so their PDF keeps the old wording.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

ALTER TABLE quotations ADD COLUMN IF NOT EXISTS attendees JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE quotations ADD COLUMN IF NOT EXISTS body_text TEXT;
