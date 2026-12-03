"""Row-level scoping shared by several modules (docs/DESIGN_DECISIONS.md DD-005).

Store roles see only enquiries and quotations that an SOR refers to.
"""

STORE_ROLES = ("Order / Store", "Store Team")


def is_store(user) -> bool:
    return bool(user) and user.get("role") in STORE_ROLES


def store_enquiry_clause(alias: str = "sales_enquiries") -> str:
    """SQL condition: an SOR exists for the enquiry in `alias`."""
    return ("EXISTS (SELECT 1 FROM sales_order_records sor_scope WHERE sor_scope.record_type='sor' "
            f"AND sor_scope.payload->>'enquiry_id' = {alias}.enquiry_id::text)")


def store_quotation_clause(alias: str = "quotations") -> str:
    """SQL condition: an SOR refers to the quotation in `alias`."""
    return ("EXISTS (SELECT 1 FROM sales_order_records sor_scope WHERE sor_scope.record_type='sor' "
            f"AND sor_scope.payload->>'quotation_id' = {alias}.quotation_id::text)")
