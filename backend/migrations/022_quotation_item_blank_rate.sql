-- Phase 6c (DD-015): a quotation line may keep a blank rate while the quotation is a Draft.
-- A kit or accessory line whose master price is missing is never auto-filled (DD-010), so the
-- rate stays empty until Sales types it. Submit for approval is refused while any rate is blank.
-- Relaxes one constraint only. No column, table or row is removed or rewritten.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)
ALTER TABLE quotation_items ALTER COLUMN rate DROP NOT NULL;
