"""Multi-part quotations (DD-014): Part A, Part B, … each with its own sale type, items,
totals, terms snapshot, note and Scope of Work.

Pure helpers shared by the service, the PDF adapter and the tests. The service owns the
SQL. Money follows the pre-Phase-5 single-part rule, applied per part:

    subtotal            = Σ quantity × rate × duration
    taxable_amount      = subtotal + freight
    tax_amount          = taxable_amount × tax_percent / 100
    total_basic_amount  = taxable_amount + security_deposit
    total_amount        = total_basic_amount + tax_amount      (the part's Grand Total)

The quotation header carries the sums over its parts.
"""
from decimal import ROUND_HALF_UP, Decimal

Q = Decimal("0.01")
# DD-016 rule 7: up to 26 parts, Part A to Part Z.
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MAX_PARTS = len(LETTERS)
# DD-016 rule 7: sale types that behave as an outright sale (sale price, no deposit,
# Payment defaults to Advance and prints last, GST hidden by default when multi-part).
OUTRIGHT_SALE_TYPES = ("Outright Sale", "Accessories (Outright)")
TOTAL_FIELDS = ("subtotal", "taxable_amount", "tax_amount", "total_basic_amount", "total_amount")
# Header columns summed over the parts (besides the totals).
SUMMED_FIELDS = ("freight", "security_deposit")


def money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Q, rounding=ROUND_HALF_UP)


def letter(position: int) -> str:
    """1 -> 'A', 2 -> 'B', …"""
    return LETTERS[position - 1] if 1 <= position <= len(LETTERS) else str(position)


def is_outright(category) -> bool:
    """Outright Sale or Accessories (Outright) (DD-016 rule 7)."""
    folded = str(category or "").strip().casefold()
    return any(folded == t.casefold() for t in OUTRIGHT_SALE_TYPES)


def default_show_tax(category) -> bool:
    """DD-014 rule 9: an Outright Sale part prints only its Total Basic Amount (GST is in
    its terms, as in the formats). Every other sale type prints GST and Grand Total.
    DD-016: Accessories (Outright) behaves the same."""
    return not is_outright(category)


def rate_or_zero(rate) -> Decimal:
    """DD-015 (6c): a blank rate counts as 0 in every total."""
    return Decimal(str(rate)) if rate not in (None, "") else Decimal("0")


def line_total(item) -> Decimal:
    return money(Decimal(str(item["quantity"])) * rate_or_zero(item.get("rate"))
                 * Decimal(str(item.get("duration") or 1)))


def part_totals(items, freight, tax_percent, security_deposit) -> dict:
    subtotal = money(sum((line_total(i) for i in items or []), Decimal("0")))
    taxable = money(subtotal + money(freight))
    tax = money(taxable * Decimal(str(tax_percent or 0)) / Decimal("100"))
    basic = money(taxable + money(security_deposit))
    return {"subtotal": subtotal, "taxable_amount": taxable, "tax_amount": tax,
            "total_basic_amount": basic, "total_amount": money(basic + tax)}


# DD-019: a month counts as 30 days. A Rental line carries a deposit only from 30 days.
DAYS_PER_MONTH = 30
DEPOSIT_MIN_DAYS = 30
RATE_UNITS = {"day": "per day", "month": "per month"}


def rate_unit_for(duration_unit) -> str:
    """'per day' / 'per month' for a Rental line's unit (None = month)."""
    return RATE_UNITS.get(duration_unit or "month", "per month")


def line_days(item) -> Decimal:
    """DD-019: the rental period of a line in days: duration × 1 (day) or × 30 (month,
    also when no unit is stored)."""
    duration = Decimal(str(item.get("duration") or 1))
    return duration if item.get("duration_unit") == "day" else duration * DAYS_PER_MONTH


def deposit_total(items) -> Decimal:
    """6d: a Rental part's security deposit: Σ quantity × deposit per unit (the line's
    snapshot, blank = 0). DD-019: only lines rented for 30 days or more count, so a
    short rental computes ₹0. No GST is charged on it."""
    return money(sum((Decimal(str(i.get("quantity") or 0)) * Decimal(str(i.get("deposit_per_unit") or 0))
                      for i in items or [] if line_days(i) >= DEPOSIT_MIN_DAYS), Decimal("0")))


def deposit_changed(part) -> bool:
    """6d: True when Sales typed a deposit that differs from the computed one."""
    computed = part.get("deposit_computed")
    return bool(part.get("deposit_overridden")) and computed is not None \
        and money(computed) != money(part.get("security_deposit"))


def header_totals(parts) -> dict:
    """Sums over the parts: the quotation's overall totals, freight and deposit."""
    return {field: money(sum((money(p.get(field)) for p in parts), Decimal("0")))
            for field in TOTAL_FIELDS + SUMMED_FIELDS}


def normalize_groups(groups, items) -> list[dict]:
    """[{group_no, title}] for every group used by the items, in number order. Titles come
    from `groups`; groups without items are dropped."""
    titles = {}
    for group in groups or []:
        group = group.model_dump() if hasattr(group, "model_dump") else dict(group)
        titles[int(group["group_no"])] = (str(group.get("title") or "").strip() or None)
    used = sorted({int(i.get("group_no") or 1) for i in items or []}) or [1]
    return [{"group_no": n, "title": titles.get(n)} for n in used]


def _suffix(index: int) -> str:
    """0 -> 'a', 25 -> 'z', 26 -> 'aa', …"""
    out = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        out = chr(97 + rest) + out
    return out


def item_numbers(items) -> list[str]:
    """Printed Sr. No. for a part's items, in order (DD-014 rule 10).

    One group: 01., 02., … Several groups: groups are renumbered 1, 2, … in group order
    and their items lettered 1a., 1b., 2a., …"""
    items = list(items or [])
    groups = sorted({int(i.get("group_no") or 1) for i in items})
    if len(groups) <= 1:
        return [f"{n:02d}." for n in range(1, len(items) + 1)]
    rank = {g: n for n, g in enumerate(groups, 1)}
    seen: dict[int, int] = {}
    out = []
    for item in items:
        g = int(item.get("group_no") or 1)
        out.append(f"{rank[g]}{_suffix(seen.get(g, 0))}.")
        seen[g] = seen.get(g, 0) + 1
    return out


def ordered_items(items) -> list[dict]:
    """A part's items grouped by group number, keeping their order within each group."""
    indexed = list(enumerate(items or []))
    indexed.sort(key=lambda pair: (int(pair[1].get("group_no") or 1), pair[0]))
    return [item for _, item in indexed]


def legacy_part(header: dict, items) -> dict:
    """A quotation without part rows (saved before migration 020 ran, or a test double)
    is one part built from its header, exactly as stored."""
    basic = header.get("total_basic_amount")
    if basic in (None, 0, Decimal("0")):
        basic = money(header.get("taxable_amount")) + money(header.get("security_deposit"))
    return {
        "part_id": None, "position": 1, "letter": "A",
        "category": header.get("category"), "title": None, "show_tax": True, "note": None,
        "groups": normalize_groups([], items),
        "tax_percent": header.get("tax_percent"), "freight": header.get("freight"),
        "security_deposit": header.get("security_deposit"),
        "subtotal": header.get("subtotal"), "taxable_amount": header.get("taxable_amount"),
        "tax_amount": header.get("tax_amount"), "total_basic_amount": basic,
        "total_amount": header.get("total_amount"),
        "terms": header.get("terms") or [], "payment_terms": header.get("payment_terms"),
        "billing_terms": header.get("billing_terms"),
        "master_terms_snapshot": header.get("master_terms_snapshot"),
        "scope_clauses": header.get("scope_clauses") or [], "scope_subtitle": header.get("scope_subtitle"),
        "items": list(items or []),
    }


# ---------------------------------------------------------------------------
# DD-015 (6c): "along with ..." text, the "changed" tag and blank rates
# ---------------------------------------------------------------------------

CHANGE_FIELDS = ("description", "quantity", "unit", "rate", "hsn_code", "sac_code", "remark")


def inclusions_text(inclusions) -> str:
    """'along with Li-on Battery, Belt Clip, ...' of a line's included accessories (shared by
    the API and the PDF). Empty when the line includes nothing."""
    from app.modules.accessories.expand import inclusions_text as text_of
    return text_of(inclusions)


def described(item) -> str:
    """The description with its "along with ..." text, as the PDF prints it (before the
    template's closing full stop)."""
    description = str(item.get("description") or "").strip()
    extra = inclusions_text(item.get("inclusions"))
    if not extra:
        return description
    return f"{description.rstrip(' .,')}, {extra}" if description else extra[0].upper() + extra[1:]


def _same_value(field, a, b) -> bool:
    if field in ("quantity", "rate"):
        if a in (None, "") or b in (None, ""):
            return a in (None, "") and b in (None, "")
        return Decimal(str(a)) == Decimal(str(b))
    if field == "unit":
        a, b = a or "Nos", b or "Nos"
    clean = lambda v: (str(v).strip() or None) if v is not None else None  # noqa: E731
    return clean(a) == clean(b)


def _inclusion_keys(inclusions):
    return sorted((str(i.get("product_id") or i.get("product_code") or i.get("name") or ""),
                   str(Decimal(str(i.get("qty") or 1)).normalize())) for i in inclusions or [])


def line_changes(item) -> list[str]:
    """Fields of a line that differ from its `origin.default` snapshot.

    A line without an origin (typed by hand, or saved before 6c) is never "changed".
    Inclusions count as changed when one was swapped, removed or added, and always when the
    line carries an Included extra (source 'extra')."""
    origin = item.get("origin")
    if not isinstance(origin, dict) or not origin.get("source"):
        return []
    default = origin.get("default") or {}
    changed = [f for f in CHANGE_FIELDS if f in default and not _same_value(f, item.get(f), default.get(f))]
    inclusions = item.get("inclusions") or []
    if (any(i.get("source") in ("swapped", "extra") for i in inclusions)
            or ("inclusions" in default and _inclusion_keys(inclusions) != _inclusion_keys(default["inclusions"]))):
        changed.append("inclusions")
    return changed


def blank_rate_lines(parts) -> list[str]:
    """'Part A 1c', 'Part B 02' (or '02' on a one-part quotation) for every line whose rate
    is blank. Submit for approval is refused while this list is not empty."""
    parts = list(parts or [])
    out = []
    for n, part in enumerate(parts, 1):
        items = ordered_items(part.get("items") or [])
        for item, number in zip(items, item_numbers(items)):
            if item.get("rate") in (None, ""):
                label = number.rstrip(".")
                out.append(f"Part {part.get('letter') or letter(n)} {label}" if len(parts) > 1 else label)
    return out
