-- CHECK constraint on sales_enquiries.status, matching EnquiryStatus in
-- app/modules/enquiries/schemas.py. Migration 013 aligned role, type and category
-- but not status. The old backend created a constraint with the same name that
-- lacked 'Order Rejected – Sales Follow-up', so it is dropped if present and recreated.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)
-- NOT VALID enforces the check on new and updated rows only, so existing rows with
-- legacy values cannot make the migration fail. Once they are remapped, run
-- ALTER TABLE sales_enquiries VALIDATE CONSTRAINT ck_sales_enquiries_status
-- The value 'Order Rejected – Sales Follow-up' uses an en dash (U+2013), as in the code.

ALTER TABLE sales_enquiries DROP CONSTRAINT IF EXISTS ck_sales_enquiries_status;
ALTER TABLE sales_enquiries ADD CONSTRAINT ck_sales_enquiries_status CHECK (status IN (
    'New','Quotation in Progress','Quotation Sent','Follow-up','Customer Confirmed',
    'PO Sent','On Hold','Lost','Won','Order Requested',
    'Order Rejected – Sales Follow-up','Expired'
)) NOT VALID;
