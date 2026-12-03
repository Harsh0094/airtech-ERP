"""Quotation terms engine (DD-011).

Ported from the old backend's services/engines/quotation_terms_engine.py, rewritten
for raw SQL. It builds the ordered Terms & Conditions list for a sale type:
  1. active master clauses flagged for the sale type, ordered by display_order then name,
  2. then the chosen Payment term, then the chosen Billing term,
with duplicates (same normalized wording) removed. It never writes anything.
"""
import re

from sqlalchemy import text

# Quotation category (sale type) -> master_quotation_terms applicability column.
CATEGORY_FIELDS = {
    "outright sale": "applicable_outright_sale",
    "airtime/frequency": "applicable_airtime_frequency",
    "airtime": "applicable_airtime_frequency",
    "frequency": "applicable_airtime_frequency",
    "rental": "applicable_rental",
    "camc": "applicable_camc",
    "namc": "applicable_namc",
}
APPLICABILITY_COLUMNS = tuple(dict.fromkeys(CATEGORY_FIELDS.values()))


def normalize_term_text(value) -> str:
    """Case-, space- and line-break-insensitive key used for duplicate detection."""
    if not value:
        return ""
    return re.sub(r"\s+", " ", str(value).strip()).casefold()


def category_field(category):
    """The applicability column for a quotation category, or None if unknown."""
    key = str(category or "").strip().casefold()
    key = re.sub(r"\s*/\s*", "/", key)
    key = re.sub(r"\s+", " ", key)
    return CATEGORY_FIELDS.get(key)


def format_selected_term(label, value) -> str:
    """'Payment: <value>.' with exactly one label prefix and one trailing full stop."""
    value = str(value or "").strip()
    if not value:
        return ""
    value = re.sub(rf"^{label}\s*:\s*", "", value, flags=re.IGNORECASE)
    value = value.rstrip(" .;:")
    return f"{label}: {value}." if value else ""


def combine_terms(master_rows, payment_terms=None, billing_terms=None):
    """Pure ordering/dedupe step. master_rows must already be filtered to the sale type;
    they are sorted here by display_order then name so callers cannot get it wrong."""
    ordered = sorted(
        master_rows,
        key=lambda r: (int(r.get("display_order") or 0), str(r.get("term_name") or "").casefold()),
    )
    candidates = [
        {"name": r.get("term_name") or "", "text": str(r.get("term_text") or "").strip(), "source": "master"}
        for r in ordered
    ]
    payment = format_selected_term("Payment", payment_terms)
    if payment:
        candidates.append({"name": "Payment Terms", "text": payment, "source": "payment"})
    billing = format_selected_term("Billing", billing_terms)
    if billing:
        candidates.append({"name": "Billing Terms", "text": billing, "source": "billing"})

    terms, seen = [], set()
    for term in candidates:
        key = normalize_term_text(term["text"])
        if not key or key in seen:
            continue
        seen.add(key)
        terms.append({**term, "sequence": len(terms) + 1})
    return terms


def build_quotation_terms(db, category, payment_terms=None, billing_terms=None):
    """Terms for a quotation of this category from the current master. [] for an unknown category."""
    field = category_field(category)
    if not field:
        return []
    rows = db.execute(text(
        "SELECT term_id, term_name, term_text, display_order FROM master_quotation_terms "
        f"WHERE is_active IS TRUE AND {field} IS TRUE "
        "ORDER BY display_order ASC, term_name ASC"
    )).mappings().all()
    return combine_terms([dict(r) for r in rows], payment_terms, billing_terms)


def snapshot_for(terms, category, payment_terms, billing_terms, generated=None):
    """The master_terms_snapshot stored on a quotation: the final (possibly edited) list.
    Each line keeps its engine source when its wording matches, otherwise 'custom'."""
    sources = {normalize_term_text(t["text"]): t["source"] for t in (generated or [])}
    return {
        "category": category,
        "payment_terms": payment_terms,
        "billing_terms": billing_terms,
        "terms": [
            {"sequence": n, "text": t, "source": sources.get(normalize_term_text(t), "custom")}
            for n, t in enumerate(terms, 1)
        ],
    }
