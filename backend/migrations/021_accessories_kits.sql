-- Phase 6b (DD-015): accessory master, model to accessory compatibility, standard sets,
-- kits (bill of materials) and the quotation line snapshot columns used by Phase 6c.
-- Add-only and idempotent: IF NOT EXISTS, ON CONFLICT DO NOTHING and NOT EXISTS guards.
-- Existing tables, columns and rows are never removed, renamed or rewritten.
-- (scripts/migrate.py splits on semicolons even inside comments, so comments must not use one.)

-- Accessories are products with a type. The CHECK sits on the ADD COLUMN, so a re-run skips it.
ALTER TABLE products ADD COLUMN IF NOT EXISTS accessory_type VARCHAR(40) CHECK (accessory_type IN (
    'Battery','Charger','Antenna','Belt Clip','Carrying Case','Earpiece/Headset','Cable','Connector',
    'Power Supply','Installation','Other'));
-- Short name printed in the "along with ..." text of a radio line, e.g. 'Li-on Battery'.
ALTER TABLE products ADD COLUMN IF NOT EXISTS inclusion_label VARCHAR(100);
-- Id of the row in docs/Airtech_Product_Catalogue_Clean.xlsx (M001, P0010), used to re-seed.
ALTER TABLE products ADD COLUMN IF NOT EXISTS catalogue_ref VARCHAR(20);
CREATE UNIQUE INDEX IF NOT EXISTS ux_products_catalogue_ref ON products (catalogue_ref)
    WHERE catalogue_ref IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_products_accessory_type ON products (accessory_type)
    WHERE accessory_type IS NOT NULL;

INSERT INTO product_categories (category_id, name) VALUES
    ('a1000000-0000-4000-8000-000000000007', 'Installation')
ON CONFLICT (name) DO NOTHING;

-- Which accessories fit which model.
CREATE TABLE IF NOT EXISTS product_compatibility (
    model_product_id UUID NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
    accessory_product_id UUID NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (model_product_id, accessory_product_id)
);
CREATE INDEX IF NOT EXISTS ix_product_compatibility_accessory ON product_compatibility (accessory_product_id);

-- Standard set of a model: one row per slot, in print order.
CREATE TABLE IF NOT EXISTS product_standard_slots (
    slot_id UUID PRIMARY KEY,
    model_product_id UUID NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
    position INTEGER NOT NULL,
    slot_type VARCHAR(40) NOT NULL,
    label VARCHAR(100) NOT NULL,
    default_accessory_id UUID REFERENCES products(product_id) ON DELETE RESTRICT,
    qty NUMERIC(16,3) NOT NULL DEFAULT 1 CHECK (qty > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (model_product_id, position)
);

-- Kits: a bill of materials offered when a product (or any product of a category) is quoted.
CREATE TABLE IF NOT EXISTS kits (
    kit_id UUID PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    applies_product_id UUID REFERENCES products(product_id) ON DELETE RESTRICT,
    applies_category_id UUID REFERENCES product_categories(category_id) ON DELETE RESTRICT,
    target_sale_type VARCHAR(40) NOT NULL DEFAULT 'Outright Sale',
    part_title VARCHAR(255) NOT NULL DEFAULT 'Outright offer for accessories of Public Mobile Radio Trunking System',
    default_remark TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'Active',
    created_by UUID,
    updated_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((applies_product_id IS NULL) <> (applies_category_id IS NULL))
);

CREATE TABLE IF NOT EXISTS kit_items (
    kit_item_id UUID PRIMARY KEY,
    kit_id UUID NOT NULL REFERENCES kits(kit_id) ON DELETE RESTRICT,
    product_id UUID NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
    qty_per_unit NUMERIC(16,3) NOT NULL CHECK (qty_per_unit > 0),
    unit VARCHAR(30) NOT NULL DEFAULT 'Nos',
    position INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_kit_items_kit ON kit_items (kit_id, position);

-- Append-only history of compatibility, standard-set and kit changes. Accessory field
-- changes stay in product_audit with every other product change.
CREATE TABLE IF NOT EXISTS accessory_master_audit (
    event_id UUID PRIMARY KEY,
    entity VARCHAR(30) NOT NULL,
    entity_id UUID NOT NULL,
    action VARCHAR(40) NOT NULL,
    actor_id UUID NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    before_data JSONB NULL,
    after_data JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_accessory_master_audit_entity ON accessory_master_audit (entity, entity_id, occurred_at);

-- Phase 6c: quotation line snapshot of its accessories and of the default it came from.
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS inclusions JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS origin JSONB;
ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS link_key VARCHAR(64);

-- Seed: the accessory lines of the 10-10-2026 formats, at the Format C prices.
-- Category is looked up by name because older databases keep their own category ids.
INSERT INTO products (product_id, category_id, product_code, brand, model_number, name, unit,
                      sale_price, gst_rate, hsn_code, sac_code, accessory_type, status)
SELECT v.product_id, c.category_id, v.product_code, 'Generic', v.model_number, v.name, v.unit,
       v.sale_price, 18, v.hsn_code, v.sac_code, v.accessory_type, 'Active'
FROM (VALUES
    (CAST('c7100000-0000-4000-8000-000000000001' AS UUID), 'Accessory', 'GENERIC-ANT-BS', 'ANT-BS', 'Antenna for Base Station', 'Nos', 4200.00, '852560111', NULL, 'Antenna'),
    (CAST('c7100000-0000-4000-8000-000000000002' AS UUID), 'Accessory', 'GENERIC-RF-BS', 'RF-BS', 'RF Cable for Base Station', 'Mtrs', 395.00, '85442010', NULL, 'Cable'),
    (CAST('c7100000-0000-4000-8000-000000000003' AS UUID), 'Accessory', 'GENERIC-NM-BS', 'NM-BS', 'N-male Connector for Base Station', 'Nos', 425.00, '85369090', NULL, 'Connector'),
    (CAST('c7100000-0000-4000-8000-000000000004' AS UUID), 'Accessory', 'GENERIC-PS-BS', 'PS-BS', 'Power Supply for Base Station', 'Nos', 3500.00, '85044090', NULL, 'Power Supply'),
    (CAST('c7100000-0000-4000-8000-000000000005' AS UUID), 'Installation', 'GENERIC-INST-BS', 'INST-BS', 'Installation charges for Base Station', 'Nos', 5000.00, NULL, '998716', 'Installation'),
    (CAST('c7100000-0000-4000-8000-000000000011' AS UUID), 'Accessory', 'GENERIC-ANT-AMP', 'ANT-AMP', 'Antenna for Amplifier', 'Nos', 4200.00, '852560111', NULL, 'Antenna'),
    (CAST('c7100000-0000-4000-8000-000000000012' AS UUID), 'Accessory', 'GENERIC-RF-AMP', 'RF-AMP', 'RF Cable for Amplifier', 'Mtrs', 395.00, '85442010', NULL, 'Cable'),
    (CAST('c7100000-0000-4000-8000-000000000013' AS UUID), 'Accessory', 'GENERIC-NM-AMP', 'NM-AMP', 'N-male Connector for Amplifier', 'Nos', 425.00, '85369090', NULL, 'Connector'),
    (CAST('c7100000-0000-4000-8000-000000000014' AS UUID), 'Accessory', 'GENERIC-TC-AMP', 'TC-AMP', 'T-Connector for Amplifier', 'Nos', 425.00, '85369090', NULL, 'Connector'),
    (CAST('c7100000-0000-4000-8000-000000000015' AS UUID), 'Accessory', 'GENERIC-PS-AMP', 'PS-AMP', 'Power Supply for Amplifier', 'Nos', 3500.00, '85044090', NULL, 'Power Supply'),
    (CAST('c7100000-0000-4000-8000-000000000016' AS UUID), 'Installation', 'GENERIC-INST-AMP', 'INST-AMP', 'Installation charges for Amplifier', 'Nos', 10000.00, NULL, '998716', 'Installation')
) AS v(product_id, category, product_code, model_number, name, unit, sale_price, hsn_code, sac_code, accessory_type)
JOIN product_categories c ON c.name = v.category
WHERE NOT EXISTS (SELECT 1 FROM products p WHERE p.product_code = v.product_code)
  AND NOT EXISTS (SELECT 1 FROM products p WHERE p.product_id = v.product_id)
  AND NOT EXISTS (SELECT 1 FROM products p WHERE lower(p.brand) = 'generic' AND lower(p.model_number) = lower(v.model_number));

-- Seed: one installation kit per category, per-unit quantities from the formats
-- (Format C: 1 Base Station and 2 Amplifiers).
INSERT INTO kits (kit_id, name, applies_category_id, target_sale_type, default_remark)
SELECT v.kit_id, v.name, c.category_id, 'Outright Sale',
       'You need to buy these items because these items can''t be reused.'
FROM (VALUES
    (CAST('c7000000-0000-4000-8000-000000000001' AS UUID), 'Base Station installation kit', 'Base Station'),
    (CAST('c7000000-0000-4000-8000-000000000002' AS UUID), 'Amplifier installation kit', 'Amplifier')
) AS v(kit_id, name, category)
JOIN product_categories c ON c.name = v.category
WHERE NOT EXISTS (SELECT 1 FROM kits k WHERE k.kit_id = v.kit_id OR k.name = v.name);

INSERT INTO kit_items (kit_item_id, kit_id, product_id, qty_per_unit, unit, position)
SELECT v.kit_item_id, v.kit_id, p.product_id, v.qty, p.unit, v.position
FROM (VALUES
    (CAST('c7200000-0000-4000-8000-000000000001' AS UUID), CAST('c7000000-0000-4000-8000-000000000001' AS UUID), 'GENERIC-ANT-BS', 1, 1),
    (CAST('c7200000-0000-4000-8000-000000000002' AS UUID), CAST('c7000000-0000-4000-8000-000000000001' AS UUID), 'GENERIC-RF-BS', 50, 2),
    (CAST('c7200000-0000-4000-8000-000000000003' AS UUID), CAST('c7000000-0000-4000-8000-000000000001' AS UUID), 'GENERIC-NM-BS', 2, 3),
    (CAST('c7200000-0000-4000-8000-000000000004' AS UUID), CAST('c7000000-0000-4000-8000-000000000001' AS UUID), 'GENERIC-PS-BS', 1, 4),
    (CAST('c7200000-0000-4000-8000-000000000005' AS UUID), CAST('c7000000-0000-4000-8000-000000000001' AS UUID), 'GENERIC-INST-BS', 1, 5),
    (CAST('c7200000-0000-4000-8000-000000000011' AS UUID), CAST('c7000000-0000-4000-8000-000000000002' AS UUID), 'GENERIC-ANT-AMP', 5, 1),
    (CAST('c7200000-0000-4000-8000-000000000012' AS UUID), CAST('c7000000-0000-4000-8000-000000000002' AS UUID), 'GENERIC-RF-AMP', 150, 2),
    (CAST('c7200000-0000-4000-8000-000000000013' AS UUID), CAST('c7000000-0000-4000-8000-000000000002' AS UUID), 'GENERIC-NM-AMP', 10, 3),
    (CAST('c7200000-0000-4000-8000-000000000014' AS UUID), CAST('c7000000-0000-4000-8000-000000000002' AS UUID), 'GENERIC-TC-AMP', 4, 4),
    (CAST('c7200000-0000-4000-8000-000000000015' AS UUID), CAST('c7000000-0000-4000-8000-000000000002' AS UUID), 'GENERIC-PS-AMP', 1, 5),
    (CAST('c7200000-0000-4000-8000-000000000016' AS UUID), CAST('c7000000-0000-4000-8000-000000000002' AS UUID), 'GENERIC-INST-AMP', 1, 6)
) AS v(kit_item_id, kit_id, product_code, qty, position)
JOIN products p ON p.product_code = v.product_code
WHERE EXISTS (SELECT 1 FROM kits k WHERE k.kit_id = v.kit_id)
  AND NOT EXISTS (SELECT 1 FROM kit_items i WHERE i.kit_item_id = v.kit_item_id);
