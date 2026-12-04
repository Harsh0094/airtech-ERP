-- Format fixes 04 Dec (DD-021). Adds columns and fills only empty category texts.
-- #18  "along with" text printed after the description of a picked product (category default, product override).
-- Deposit switch  auto or none per Rental part (NULL = auto, as saved quotations behave today).
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

ALTER TABLE product_categories ADD COLUMN IF NOT EXISTS along_with_text VARCHAR(500);
ALTER TABLE products ADD COLUMN IF NOT EXISTS along_with_text VARCHAR(500);
ALTER TABLE quotation_parts ADD COLUMN IF NOT EXISTS deposit_mode VARCHAR(10);

UPDATE product_categories SET along_with_text = 'N-male Connectors, T-Connectors, Low Loss RF Cable, 7.5 DB Antennas & power Supply etc.'
    WHERE name = 'Amplifier' AND along_with_text IS NULL;
UPDATE product_categories SET along_with_text = 'Microphone, DC Cable, Bracket, Connectors, RF Cables, Antennas & Power Supply etc.'
    WHERE name = 'Base Station' AND along_with_text IS NULL;
