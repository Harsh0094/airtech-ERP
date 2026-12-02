"""Rental Scope of Work (DD-013, aligned with the 10-10-2026 formats in DD-014).

The clause wording and the damage-charge schedule follow the latest Airtech formats
(docs/reference/formate/*.docx). They are only defaults: a quotation stores its own
scope snapshot (scope_json, scope_subtitle) and is never re-read from these constants.
"""
from decimal import Decimal, InvalidOperation

from sqlalchemy import text


# Standard damage-charge schedule. "equipment" decides which rows a quotation gets:
# walkie_talkie (handsets), base_station, amplifier, or shared (base station or amplifier).
# Shared rows carry "base_only" wording, used for a base station without an amplifier.
DAMAGE_TABLE_ROWS = [
    {"sr": 1, "description": "PTT Switch for Walkie-talkie", "rate": "350", "equipment": "walkie_talkie"},
    {"sr": 2, "description": "PTT Bezel for Walkie-talkie", "rate": "350", "equipment": "walkie_talkie"},
    {"sr": 3, "description": "Antenna for Walkie-talkie", "rate": "2100", "equipment": "walkie_talkie"},
    {"sr": 4, "description": "Belt Clip for Walkie-talkie", "rate": "450", "equipment": "walkie_talkie"},
    {"sr": 5, "description": "Charger Tray for Walkie-talkie", "rate": "1500", "equipment": "walkie_talkie"},
    {"sr": 6, "description": "Charger Adaptor for Walkie-talkie", "rate": "1500", "equipment": "walkie_talkie"},
    {"sr": 7, "description": "Battery for Walkie-talkie", "rate": "4200", "equipment": "walkie_talkie"},
    {"sr": 8, "description": "Volume Knob for Walkie-talkie", "rate": "175", "equipment": "walkie_talkie"},
    {"sr": 9, "description": "Channel Knob for Walkie-talkie", "rate": "175", "equipment": "walkie_talkie"},
    {"sr": 10, "description": "Housing for Walkie-talkie", "rate": "1800", "equipment": "walkie_talkie"},
    {"sr": 11, "description": "Volume/Channel Pot", "rate": "850", "equipment": "walkie_talkie"},
    {"sr": 12, "description": "Leather Carrying Case", "rate": "550", "equipment": "walkie_talkie"},
    {"sr": 13, "description": "LCD Display for Walkie-talkie", "rate": "2600", "equipment": "walkie_talkie"},
    {"sr": 14, "description": "Keypad for Walkie-talkie", "rate": "1325", "equipment": "walkie_talkie"},
    {"sr": 15, "description": "Full Damaged Walkie-talkie due to water seepage/ mis-handling", "rate": "37000", "equipment": "walkie_talkie"},
    {"sr": 16, "description": "GP Antenna for Base Station / Amplifier", "rate": "4200", "equipment": "shared",
     "base_only": "GP Antenna for Base Station"},
    {"sr": 17, "description": "DC Cable for Base Station/Amplifier", "rate": "650", "equipment": "shared",
     "base_only": "DC Cable for Base Station"},
    {"sr": 18, "description": "Power Supply for Base Station/Amplifier", "rate": "3500", "equipment": "shared",
     "base_only": "Power Supply for Base Station"},
    {"sr": 19, "description": "Microphone for Base Station/Amplifier", "rate": "3500", "equipment": "shared",
     "base_only": "Microphone for Base Station"},
    {"sr": 20, "description": "Mounting Bracket for Base Station/Amplifier", "rate": "1500", "equipment": "shared",
     "base_only": "Mounting Bracket for Base Station"},
    {"sr": 21, "description": "Low loss RF Cable Base Station/Amplifier, per meter", "rate": "395", "equipment": "shared",
     "base_only": "Low loss RF Cable Base Station, per meter"},
    {"sr": 22, "description": "N-male / T connector of Low Loss Cable of Base Station /Amplifier", "rate": "425", "equipment": "shared",
     "base_only": "N-male / T connector of Low Loss Cable of Base Station"},
    {"sr": 23, "description": "Display of Base Radio/Amplifier", "rate": "2500", "equipment": "shared",
     "base_only": "Display of Base Radio"},
    {"sr": 24, "description": "Keypad of Base Radio/ Amplifier", "rate": "1650", "equipment": "shared",
     "base_only": "Keypad of Base Radio"},
    {"sr": 25, "description": "Full Damaged Base Station due to water seepage/ mis-handling", "rate": "45000", "equipment": "base_station"},
    {"sr": 26, "description": "Full Damaged Amplifier due to water seepage/ mis-handling", "rate": "95000", "equipment": "amplifier"},
]

TABLE_NOTE = "Above quoted rates are exclusive of GST & same will be applicable extra at actual the time of billing (if any)"

# The clause the damage table is attached to (0-based): "... the charges mentioned below table ...".
DAMAGE_CLAUSE_INDEX = 12

# The 24 standard rental clauses of the 10-10-2026 formats. "{customer}" stands for
# "Client Company Name" (the customer's company, or name).
RENTAL_SCOPE_TEXT = [
    'The equipment to be used by the representatives of “{customer}” hereinafter called “The User”.',
    'The User will Permit Airtech Solutions India Private Limited hereinafter called ‘The Owner’ and all persons authorized by The Owner at all reasonable times with prior written notice of 48 (Forty Eight) hours (immediately in case of an emergency) to inspect, view, examine the state and condition of the Equipment or preventive maintenance of equipments and for this purpose permit entry in the said Premises where the Equipment is used or lying.',
    'The inspection / examine the state and condition of the Equipment or preventive maintenance of equipments will be carried out as per the convenient of the Owner and neither it is a part of contract nor related with rental bills.',
    'Any notice required to be given by either Party to the other Party shall be in writing and sent by E-mail/Registered Post A.D./reputed courier (with proof of delivery) to the Party for whom it is intended at the address given in this Agreement or such other address as shall have been notified to the other Party in writing for that purpose. Notices shall be marked for the attention of “Director” in the case of the Owner and for the attention of “{customer}” in the case of the User.',
    'The User shall have an uninterrupted use of the Equipment throughout the Term of this Agreement on the terms and conditions mentioned herein. The Equipment provided by the Owner shall be in good working condition. The Owner shall, on being informed by the User, forthwith repair / replace the Equipment that are not in a good working condition.',
    'All equipment are covered under the Owner’s warranty for entire contract period, against any manufacturing defect. The Owner will repair / replace the faulty equipment within 3-4 working days, without any charges. But the warranty does not cover any damage because of mishandling / burnt / water seepage / misplace / theft etc., of equipment or it’s part.',
    'In the event of the Equipment being under warranty repair beyond 5 (Five) working days from the date of complaint made by the User to the Owner; then the Rental Charges for the period of delay/per set shall be excluded from payment and the Owner shall give a credit note to the User in respect thereof and which shall be adjusted/deducted from the Rental Charges payable for the subsequent month.',
    'In the event of the Equipment being under non warranty repair (due to damage because of mishandling / burnt / water seepage / misplace / theft etc.), the Owner shall send the quotation within 2 - 3 working days to the User and the User shall approve the quotation in writing. Thereafter, the Owner shall repair & hand over the non-warranty repaired equipment or replaced equipment within 3-4 working days to the User.',
    'In the event of the non-warranty equipment being under repair / replacement beyond 5 (Five) working days from the date of approval by the User to the Owner; then the Rental Charges for the period of delay/per set shall be excluded from payment and the Owner shall give a credit note to the User in respect thereof and which shall be adjusted/deducted from the Rental Charges payable for the subsequent month.',
    'In the event of delay in approval of quotation of non-warranty equipment by the User, than there shall be no deduction / adjustment in rental charges.',
    'It is clearly understood by the User that the Equipment are the assets of the Owner and it has to be used safely and kept in safe custody during the Term of this Contract.',
    'In the event of misplace / loss / theft of Walkie-talkie, the User shall inform to the local police station & copy of FIR to be submitted to The Owner, because it is a licensed equipment.',
    'During the Term of this contract/work order, the User shall be responsible for damage equipment (due to mishandling / burnt / water seepage / misplace / theft) in whole or part. In case equipment or it’s part is damage, then the charges mentioned below table shall be paid (as applicable) by the User to the Owner:',
    'In case the User does not want to pay the Charges of damage equipment or it’s part (damage due to mishandling / burnt / water seepage / misplace / theft) to the Owner (as mentioned in above table), than the User is free to buy any original equipment in whole or in part from his other sources and return to the Owner in place of damage equipment.',
    'In the event of fully damaged / lost of equipment by the User, the rental charges will be applicable, till the date the User pay the amount to the Owner. On receipt of the payment of full damaged / lost equipment, the Owner shall handover another equipment to the User within 2 working days.',
    'The User shall intimate to the Owner in writing it’s intention of renewing the contract/work order by at least 30 days prior to the completion / expiry Date of contract/work order.',
    'In the event of completion / expiry / termination of contract/work order, the User shall return the equipment & it’s accessories in good condition, subject to normal wear & tear, within 2 days to the Owner or else the rental & charges would be applicable for the entire month. The User shall settle the balance amount of Rental or damage (if any) within 15 days.',
    'The rental charges of equipment will be applicable from the date of installation to the date of equipment returned by the User to the Owner.',
    'In the event of equipment are not used by the User due to natural calamities, disaster, strike, pandemic etc. or by any other reason, there shall be no deduction / adjustment in charges.',
    'The User is responsible to pay the rental as mentioned in Price Schedule of this Agreement, in the beginning of month. In the event of equipment are deactivated by the Owner due to irregular payment (rental/ damages), there shall be no adjustment in rental charges, for the deactivated period.',
    'The Owner is responsible to inform to the User in writing before deactivation of equipment, minimum 7 days in advance.',
    'In the event of deactivation of equipment, the re-activation charges Rs.300.00 per unit will be applicable and to be paid by the User to the Owner at the time of re-activation only.',
    'Jurisdiction: Navi Mumbai.',
    'Either Party may terminate / discontinue the “RENTAL” contract with or without cause by giving “One Month” prior written Notice (i.e., from 1st day of Month to Last day of Month) to the other Party.',
]

# Not in the formats: appended as the last clause only when the rental has a security deposit.
DEPOSIT_CLAUSE = ('The Owner shall refund the Security Deposit within two working days from the date of '
                  'receipt equipment back in good condition or after deduction of damage charges if any '
                  '(Except normal wear & tear).')

RENTAL_SUBTITLE = "RENTAL EQUIPMENT"

# Product master category name -> damage-table equipment tag.
_CATEGORY_EQUIPMENT = {
    "handset": "walkie_talkie",
    "walkie-talkie": "walkie_talkie",
    "walkie talkie": "walkie_talkie",
    "base station": "base_station",
    "amplifier": "amplifier",
}


def scope_subtitle(category) -> str:
    """'RENTAL EQUIPMENT' for Rental, the category name otherwise."""
    return RENTAL_SUBTITLE if category == "Rental" else str(category or "")


def _table_row(row: dict, base_only: bool = False) -> dict:
    out = {k: v for k, v in row.items() if k != "base_only"}
    if base_only and row.get("base_only"):
        out["description"] = row["base_only"]
    return out


def default_rental_clauses(customer) -> list[dict]:
    """The 24 standard clauses with the customer inserted and the full damage table attached."""
    customer = (str(customer or "").strip()) or "The User"
    clauses = [{"text": clause.format(customer=customer)} for clause in RENTAL_SCOPE_TEXT]
    clauses[DAMAGE_CLAUSE_INDEX]["damage_table"] = [_table_row(row) for row in DAMAGE_TABLE_ROWS]
    clauses[DAMAGE_CLAUSE_INDEX]["table_note"] = TABLE_NOTE
    return clauses


def _keyword_equipment(item) -> set[str]:
    """The old backend's keyword matching on description / name / code."""
    found: set[str] = set()
    value = " ".join(
        str(item.get(key) or "").strip().lower()
        for key in ("description", "product_name", "product_code", "category")
    )
    code = str(item.get("product_code") or "").strip().upper()
    if (
        any(token in value for token in (
            "walkie", "handset", "portable radio", "two way portable",
            "two-way portable", "nx-3420", "nx3420",
        ))
        or code.startswith(("HS-", "HT-"))
    ):
        found.add("walkie_talkie")
    if "base station" in value or "base radio" in value or code.startswith("BS-"):
        found.add("base_station")
    if "amplifier" in value or " amp" in f" {value}" or code.startswith("AMP-"):
        found.add("amplifier")
    return found


def product_categories(db, items) -> dict[str, str]:
    """product_id -> product master category name, for the items linked to a product."""
    ids = sorted({str(i["product_id"]) for i in items or [] if i.get("product_id")})
    if not ids:
        return {}
    rows = db.execute(text(
        "SELECT CAST(p.product_id AS text) AS product_id, c.name AS category "
        "FROM products p JOIN product_categories c ON c.category_id = p.category_id "
        "WHERE CAST(p.product_id AS text) = ANY(:ids)"), {"ids": ids}).mappings().all()
    return {str(r["product_id"]): str(r["category"] or "") for r in rows}


def scope_equipment(items, categories: dict[str, str] | None = None) -> set[str]:
    """Equipment present in the items. A line linked to the product master uses its
    category; a free-text line (or an unknown product) falls back to keyword matching."""
    categories = categories or {}
    found: set[str] = set()
    for item in items or []:
        pid = str(item.get("product_id") or "")
        if pid and pid in categories:
            tag = _CATEGORY_EQUIPMENT.get(categories[pid].strip().lower())
            if tag:
                found.add(tag)
        else:
            found |= _keyword_equipment(item)
    return found


def damage_rows_for(equipment: set[str]) -> list[dict]:
    """Damage rows for the equipment. Shared rows appear with a base station or an
    amplifier, worded "Base Station" only when there is a base station and no amplifier."""
    base_only = "base_station" in equipment and "amplifier" not in equipment
    rows = []
    for row in DAMAGE_TABLE_ROWS:
        tag = row["equipment"]
        if tag in ("walkie_talkie", "base_station", "amplifier") and tag in equipment:
            rows.append(_table_row(row))
        elif tag == "shared" and equipment & {"base_station", "amplifier"}:
            rows.append(_table_row(row, base_only))
    return rows


def has_deposit(deposit) -> bool:
    try:
        return Decimal(str(deposit or 0).replace(",", "")) > 0
    except (InvalidOperation, ValueError):
        return False


def _is_deposit_clause(clause) -> bool:
    return "refund the security deposit" in clause_text(clause).lower()


def without_unused_deposit_clause(clauses, deposit):
    """Keep the "Owner shall refund the Security Deposit" clause only with a deposit > 0."""
    if has_deposit(deposit) or not isinstance(clauses, list):
        return clauses
    return [c for c in clauses if not _is_deposit_clause(c)]


def with_deposit_clause(clauses, deposit):
    """Default scope only: append the refund clause when the rental has a deposit > 0."""
    clauses = without_unused_deposit_clause(clauses, deposit)
    if has_deposit(deposit) and not any(_is_deposit_clause(c) for c in clauses):
        clauses = [*clauses, {"text": DEPOSIT_CLAUSE}]
    return clauses


def clause_text(clause) -> str:
    return str(clause if isinstance(clause, str) else (clause or {}).get("text", ""))


def normalize_clauses(clauses) -> list[dict]:
    """Stored form: [{text, damage_table?, table_note?}]. Plain strings (older quotations
    and simple API clients) become {text}. Blank clauses are dropped."""
    out = []
    for clause in clauses or []:
        if hasattr(clause, "model_dump"):
            clause = clause.model_dump(exclude_none=True)
        if isinstance(clause, str):
            clause = {"text": clause}
        if not isinstance(clause, dict):
            continue
        body = str(clause.get("text") or "").strip()
        if not body:
            continue
        entry = {"text": body}
        # An empty table is kept so it stays on its clause; the PDF prints only rows.
        if isinstance(clause.get("damage_table"), list):
            entry["damage_table"] = [dict(r) for r in clause["damage_table"]]
            if clause.get("table_note"):
                entry["table_note"] = str(clause["table_note"])
        out.append(entry)
    return out


def build_scope(db, category, customer, items, deposit) -> list[dict]:
    """Default scope for a new quotation: the rental clauses for Rental, nothing otherwise."""
    if category != "Rental":
        return []
    clauses = default_rental_clauses(customer)
    rows = damage_rows_for(scope_equipment(items, product_categories(db, items)))
    for clause in clauses:
        if "damage_table" in clause:
            clause["damage_table"] = rows
    return with_deposit_clause(clauses, deposit)


def customer_for(enquiry) -> str:
    """The name inserted into the clauses: the company, else the customer name."""
    enquiry = enquiry or {}
    return str(enquiry.get("company_name") or enquiry.get("customer_name") or "").strip()
