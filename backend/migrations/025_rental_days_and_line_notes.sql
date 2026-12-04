-- QA round 1 step 3 (DD-019). Adds columns only. Nothing is dropped, renamed or rewritten.
-- REQ-01  separate daily rental price on the product master (blank = missing, never calculated).
-- REQ-01  default duration unit (day or month) of a quotation part, for its new lines.
-- DD-018  per-line note printed under the description (bold "Note:", yellow).
-- quotation_items.duration_unit and rate_unit already exist (migration 014) and are reused.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

ALTER TABLE products ADD COLUMN IF NOT EXISTS rental_price_daily NUMERIC(12,2);
ALTER TABLE quotation_parts ADD COLUMN IF NOT EXISTS duration_unit VARCHAR(10);
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS note TEXT;
