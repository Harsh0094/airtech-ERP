-- Owner feedback B1-B8 before 7g (DD-016).
-- Adds columns and tables only. Nothing is dropped, renamed or rewritten, so existing rows keep their values.
-- B1  contact designation on the enquiry ("Kind Attn. / Ref.: name, designation").
-- B2  country code of the mobile number (default +91 is applied by the API, old rows stay NULL).
-- B3  per-month counter for ENQ-MMYYYY-NN numbers. Existing enquiry numbers are not touched.
-- B4  Admin-managed quotation subject templates, seeded with four complete subjects.
-- B7  own T&C flag for the Accessories (Outright) part type, seeded from the Outright Sale flag.
-- B8  how the quotation PDFs were attached when sent (combined or one PDF per part).
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

ALTER TABLE sales_enquiries ADD COLUMN IF NOT EXISTS contact_designation VARCHAR(160);
ALTER TABLE sales_enquiries ADD COLUMN IF NOT EXISTS phone_country_code VARCHAR(6);

CREATE TABLE IF NOT EXISTS enquiry_number_counters (
    period CHAR(6) PRIMARY KEY,
    last_value INTEGER NOT NULL
);

ALTER TABLE master_quotation_terms ADD COLUMN IF NOT EXISTS applicable_accessories BOOLEAN NOT NULL DEFAULT FALSE;
UPDATE master_quotation_terms SET applicable_accessories = TRUE
    WHERE applicable_outright_sale = TRUE AND applicable_accessories = FALSE;

CREATE TABLE IF NOT EXISTS quotation_subject_templates (
    template_id UUID PRIMARY KEY,
    subject_text VARCHAR(1000) NOT NULL,
    sale_type VARCHAR(120),
    display_order INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by UUID NULL,
    updated_by UUID NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_quotation_subject_templates_text
    ON quotation_subject_templates (lower(subject_text));
CREATE INDEX IF NOT EXISTS ix_quotation_subject_templates_active_order
    ON quotation_subject_templates (is_active, display_order);

INSERT INTO quotation_subject_templates (template_id, subject_text, sale_type, display_order, is_active)
SELECT v.template_id, v.subject_text, v.sale_type, v.display_order, TRUE
FROM (VALUES
    ('6f1d2a10-0b5e-4c11-9a01-0000000d0161'::uuid, 'Quotation for Rental of Walkie-talkies', 'Rental', 10),
    ('6f1d2a10-0b5e-4c11-9a01-0000000d0162'::uuid, 'Quotation for Rental of Walkie-talkies, Base Station & Amplifiers', 'Rental', 20),
    ('6f1d2a10-0b5e-4c11-9a01-0000000d0163'::uuid, 'Quotation for Outright Sale of Walkie-talkies', 'Outright Sale', 30),
    ('6f1d2a10-0b5e-4c11-9a01-0000000d0164'::uuid, 'Quotation for AMC of Walkie-talkies', 'CAMC', 40)
) AS v (template_id, subject_text, sale_type, display_order)
WHERE NOT EXISTS (
    SELECT 1 FROM quotation_subject_templates t WHERE lower(t.subject_text) = lower(v.subject_text)
);

ALTER TABLE quotations ADD COLUMN IF NOT EXISTS send_pdf_mode VARCHAR(20)
    CHECK (send_pdf_mode IS NULL OR send_pdf_mode IN ('combined', 'per_part'));
