-- Align CHECK constraints with the values the code uses. Some databases carry these
-- constraints from a schema older than 000_core_schema.sql, and fresh databases have none.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)
-- Each constraint is dropped if present and recreated, so old and fresh databases end
-- up identical. NOT VALID enforces the check on new/updated rows only: existing rows
-- with legacy values are left untouched and the migration cannot fail on existing data.
-- Once legacy values are remapped, run ALTER TABLE <table> VALIDATE CONSTRAINT <name>

-- Roles: UserRole in app/modules/auth/schemas.py
ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_role;
ALTER TABLE users ADD CONSTRAINT ck_users_role CHECK (role IN (
    'Admin','Sales','Sales Manager','SDE','Order / Store','Store Team','Accounts'
)) NOT VALID;

-- Enquiry type: EnquiryType in app/modules/enquiries/schemas.py
ALTER TABLE sales_enquiries DROP CONSTRAINT IF EXISTS ck_sales_enquiries_type;
ALTER TABLE sales_enquiries ADD CONSTRAINT ck_sales_enquiries_type CHECK (enquiry_type IN (
    'New Client','Existing Client - Repeat Order','Maintenance Renewal','Service Query'
)) NOT VALID;

-- Enquiry category: EnquiryCategory in app/modules/enquiries/schemas.py
ALTER TABLE sales_enquiries DROP CONSTRAINT IF EXISTS ck_sales_enquiries_category;
ALTER TABLE sales_enquiries ADD CONSTRAINT ck_sales_enquiries_category CHECK (enquiry_category IN (
    'Outright Sale','Rental','Airtime/Frequency','CAMC','NAMC'
)) NOT VALID;
