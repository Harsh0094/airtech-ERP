-- Minimal schema required by the existing Airtech backend APIs.
-- IF NOT EXISTS keeps established installations intact.
CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    email VARCHAR(320) NOT NULL UNIQUE,
    role VARCHAR(60) NOT NULL DEFAULT 'Sales',
    password_hash TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'Active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id UUID PRIMARY KEY,
    name VARCHAR(240) NOT NULL,
    phone VARCHAR(60),
    email VARCHAR(320),
    address TEXT,
    contact_person VARCHAR(240),
    gst_number VARCHAR(80),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sales_enquiries (
    enquiry_id UUID PRIMARY KEY,
    enquiry_number VARCHAR(60) NOT NULL UNIQUE,
    customer_id UUID NULL,
    customer_name VARCHAR(240) NOT NULL,
    company_name VARCHAR(240),
    contact_person VARCHAR(240),
    email VARCHAR(320),
    phone VARCHAR(80),
    landline_number VARCHAR(80),
    meeting_with JSONB,
    address TEXT,
    site_name VARCHAR(240),
    site_address TEXT,
    enquiry_type VARCHAR(120) NOT NULL,
    enquiry_category VARCHAR(160) NOT NULL,
    requirement TEXT NOT NULL,
    source VARCHAR(160),
    created_by_user_id UUID NOT NULL,
    created_by_name VARCHAR(160),
    assigned_to_user_id UUID NULL,
    assigned_to_name VARCHAR(160),
    status VARCHAR(80) NOT NULL DEFAULT 'New',
    priority VARCHAR(40),
    next_follow_up_at TIMESTAMPTZ NULL,
    remarks TEXT,
    lost_reason VARCHAR(120),
    lost_reason_details TEXT,
    lost_at TIMESTAMPTZ NULL,
    lost_by_user_id UUID NULL,
    reopen_note TEXT,
    reopened_at TIMESTAMPTZ NULL,
    reopened_by_user_id UUID NULL,
    contact_id UUID NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_sales_enquiries_owner_status
    ON sales_enquiries(assigned_to_user_id,status,created_at DESC);
CREATE INDEX IF NOT EXISTS ix_sales_enquiries_creator
    ON sales_enquiries(created_by_user_id,created_at DESC);

CREATE TABLE IF NOT EXISTS quotations (
    quotation_id UUID PRIMARY KEY,
    quotation_number VARCHAR(80) NOT NULL,
    enquiry_id UUID NOT NULL,
    customer_id UUID NULL,
    customer_name VARCHAR(240),
    company_name VARCHAR(240),
    contact_person VARCHAR(240),
    email VARCHAR(320),
    phone VARCHAR(80),
    billing_address TEXT,
    site_name VARCHAR(240),
    site_address TEXT,
    category VARCHAR(120) NOT NULL,
    quotation_date DATE NOT NULL,
    valid_until DATE NOT NULL,
    subject TEXT NOT NULL,
    requirement TEXT,
    revision INTEGER NOT NULL DEFAULT 1,
    revision_number INTEGER NOT NULL DEFAULT 1,
    parent_quotation_id UUID NULL,
    revision_reason TEXT,
    status VARCHAR(40) NOT NULL DEFAULT 'Draft',
    is_latest_revision BOOLEAN NOT NULL DEFAULT TRUE,
    validity_days INTEGER NOT NULL DEFAULT 30,
    tax_percent NUMERIC(7,3) NOT NULL DEFAULT 18,
    tax_type VARCHAR(20) NOT NULL DEFAULT 'GST',
    freight NUMERIC(16,2) NOT NULL DEFAULT 0,
    security_deposit NUMERIC(16,2) NOT NULL DEFAULT 0,
    discount NUMERIC(16,2) NOT NULL DEFAULT 0,
    subtotal NUMERIC(16,2) NOT NULL DEFAULT 0,
    total_basic_amount NUMERIC(16,2) NOT NULL DEFAULT 0,
    taxable_amount NUMERIC(16,2) NOT NULL DEFAULT 0,
    tax_amount NUMERIC(16,2) NOT NULL DEFAULT 0,
    total NUMERIC(16,2) NOT NULL DEFAULT 0,
    total_amount NUMERIC(16,2) NOT NULL DEFAULT 0,
    terms_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    scope_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    recipient VARCHAR(320),
    sent_at TIMESTAMPTZ NULL,
    follow_up_at TIMESTAMPTZ NULL,
    created_by_user_id UUID NULL,
    created_by_name VARCHAR(160),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_quotations_enquiry_created
    ON quotations(enquiry_id,created_at DESC);
CREATE INDEX IF NOT EXISTS ix_quotations_status
    ON quotations(status,updated_at DESC);

CREATE TABLE IF NOT EXISTS quotation_items (
    item_id UUID PRIMARY KEY,
    quotation_id UUID NOT NULL REFERENCES quotations(quotation_id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    product_code VARCHAR(120),
    product_name VARCHAR(240),
    quantity NUMERIC(16,3) NOT NULL,
    unit VARCHAR(60) NOT NULL DEFAULT 'Nos',
    rate NUMERIC(16,2) NOT NULL,
    rate_unit VARCHAR(100),
    duration NUMERIC(16,3) NOT NULL DEFAULT 1,
    payment_terms TEXT,
    billing_terms TEXT,
    line_total NUMERIC(16,2) NOT NULL DEFAULT 0,
    position INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_quotation_items_order
    ON quotation_items(quotation_id,position,item_id);

CREATE TABLE IF NOT EXISTS quotation_status_history (
    history_id UUID PRIMARY KEY,
    quotation_id UUID NOT NULL REFERENCES quotations(quotation_id) ON DELETE CASCADE,
    previous_status VARCHAR(40),
    new_status VARCHAR(40) NOT NULL,
    changed_by_user_id UUID NOT NULL,
    changed_by_name VARCHAR(160),
    note TEXT,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_quotation_status_history
    ON quotation_status_history(quotation_id,changed_at);
