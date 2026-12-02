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
LETTERS = "ABCDEFGH"
TOTAL_FIELDS = ("subtotal", "taxable_amount", "tax_amount", "total_basic_amount", "total_amount")
# Header columns summed over the parts (besides the totals).
SUMMED_FIELDS = ("freight", "security_deposit")


def money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Q, rounding=ROUND_HALF_UP)


def letter(position: int) -> str:
    """1 -> 'A', 2 -> 'B', …"""
    return LETTERS[position - 1] if 1 <= position <= len(LETTERS) else str(position)


def default_show_tax(category) -> bool:
    """DD-014 rule 9: an Outright Sale part prints only its Total Basic Amount (GST is in
    its terms, as in the formats). Every other sale type prints GST and Grand Total."""
    return category != "Outright Sale"


def line_total(item) -> Decimal:
    return money(Decimal(str(item["quantity"])) * Decimal(str(item["rate"]))
                 * Decimal(str(item.get("duration") or 1)))


def part_totals(items, freight, tax_percent, security_deposit) -> dict:
    subtotal = money(sum((line_total(i) for i in items or []), Decimal("0")))
    taxable = money(subtotal + money(freight))
    tax = money(taxable * Decimal(str(tax_percent or 0)) / Decimal("100"))
    basic = money(taxable + money(security_deposit))
    return {"subtotal": subtotal, "taxable_amount": taxable, "tax_amount": tax,
            "total_basic_amount": basic, "total_amount": money(basic + tax)}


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
