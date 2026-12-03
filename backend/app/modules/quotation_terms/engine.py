"""Quotation terms engine (DD-011).

Ported from the old backend's services/engines/quotation_terms_engine.py, rewritten
for raw SQL. It builds the ordered Terms & Conditions list for a sale type:
  1. active master clauses flagged for the sale type, ordered by display_order then name,
  2. then the chosen Payment term, then the chosen Billing term
     (6d: an Outright Sale part prints Payment last, after Billing),
with duplicates (same normalized wording) removed. It never writes anything.
"""
import re

from sqlalchemy import text

from app.modules.quotations.parts import is_outright

# Quotation category (sale type) -> master_quotation_terms applicability column.
CATEGORY_FIELDS = {
    "outright sale": "applicable_outright_sale",
    "airtime/frequency": "applicable_airtime_frequency",
    "airtime": "applicable_airtime_frequency",
    "frequency": "applicable_airtime_frequency",
    "rental": "applicable_rental",
    "camc": "applicable_camc",
    "namc": "applicable_namc",
    # DD-016 rule 7: own clauses, seeded from Outright Sale by migration 024.
    "accessories (outright)": "applicable_accessories",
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


# 6d: an Outright Sale part with no Payment choice gets "Advance" (an existing Payment
# option, migration 017), printed as its last term.
OUTRIGHT_SALE = "Outright Sale"
OUTRIGHT_DEFAULT_PAYMENT = "Advance"
_PAYMENT_LINE = re.compile(r"^\s*payment\s*:", re.IGNORECASE)
# "valid for 60days", "valid for 30 days," … in a validity clause.
_VALIDITY_CLAUSE = re.compile(r"\bvalid(ity)?\b", re.IGNORECASE)
_DAYS = re.compile(r"\d+\s*-?\s*days?\b", re.IGNORECASE)


def payment_last(category) -> bool:
    """Outright Sale and Accessories (Outright) (DD-016 rule 7)."""
    return is_outright(category)


def default_payment(category, payment_terms):
    """The Payment choice of a part: the chosen one, else "Advance" for Outright Sale."""
    value = str(payment_terms or "").strip()
    if value:
        return value
    return OUTRIGHT_DEFAULT_PAYMENT if payment_last(category) else None


def is_payment_line(text_) -> bool:
    return bool(_PAYMENT_LINE.match(str(text_ or "")))


def outright_terms(terms, payment_terms):
    """6d: an Outright Sale part's terms with its Payment line last. A list without a
    Payment line gets one for the part's Payment choice."""
    terms = [str(t) for t in terms or []]
    payment = [t for t in terms if is_payment_line(t)]
    if not payment:
        line = format_selected_term("Payment", payment_terms)
        payment = [line] if line else []
    return [t for t in terms if not is_payment_line(t)] + payment


def apply_validity(terms, days):
    """6d: the number of days in every validity clause ("This offer is valid for 60days …")
    follows the quotation's validity period. Other lines are untouched."""
    try:
        days = int(days)
    except (TypeError, ValueError):
        return [str(t) for t in terms or []]
    if days <= 0:
        return [str(t) for t in terms or []]
    return [_DAYS.sub(f"{days} days", str(t), count=1) if _VALIDITY_CLAUSE.search(str(t)) else str(t)
            for t in terms or []]


def combine_terms(master_rows, payment_terms=None, billing_terms=None, payment_at_end=False):
    """Pure ordering/dedupe step. master_rows must already be filtered to the sale type;
    they are sorted here by display_order then name so callers cannot get it wrong.
    payment_at_end (Outright Sale, 6d) puts the Payment term after the Billing term."""
    ordered = sorted(
        master_rows,
        key=lambda r: (int(r.get("display_order") or 0), str(r.get("term_name") or "").casefold()),
    )
    candidates = [
        {"name": r.get("term_name") or "", "text": str(r.get("term_text") or "").strip(), "source": "master"}
        for r in ordered
    ]
    payment = format_selected_term("Payment", payment_terms)
    if payment and not payment_at_end:
        candidates.append({"name": "Payment Terms", "text": payment, "source": "payment"})
    billing = format_selected_term("Billing", billing_terms)
    if billing:
        candidates.append({"name": "Billing Terms", "text": billing, "source": "billing"})
    if payment and payment_at_end:
        candidates.append({"name": "Payment Terms", "text": payment, "source": "payment"})

    terms, seen = [], set()
    for term in candidates:
        key = normalize_term_text(term["text"])
        if not key or key in seen:
            continue
        seen.add(key)
        terms.append({**term, "sequence": len(terms) + 1})
    return terms


def build_quotation_terms(db, category, payment_terms=None, billing_terms=None, validity_days=None):
    """Terms for a quotation of this category from the current master. [] for an unknown category.
    6d: an Outright Sale part defaults its Payment to "Advance" and prints it last; validity
    clauses take the quotation's validity days when given."""
    field = category_field(category)
    if not field:
        return []
    payment_terms = default_payment(category, payment_terms)
    rows = db.execute(text(
        "SELECT term_id, term_name, term_text, display_order FROM master_quotation_terms "
        f"WHERE is_active IS TRUE AND {field} IS TRUE "
        "ORDER BY display_order ASC, term_name ASC"
    )).mappings().all()
    terms = combine_terms([dict(r) for r in rows], payment_terms, billing_terms,
                          payment_at_end=payment_last(category))
    if validity_days:
        texts = apply_validity([t["text"] for t in terms], validity_days)
        terms = [{**t, "text": new} for t, new in zip(terms, texts)]
    return terms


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
