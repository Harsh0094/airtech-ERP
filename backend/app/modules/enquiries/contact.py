"""Contact number rules of an enquiry (DD-016 rule 2).

Mobile: a country code (default +91) and digits only. +91 needs exactly 10 digits,
other codes 4-14. Landline: digits, spaces, - ( ) + with 6-15 digits in total.
At least one of mobile or landline is required. Older rows are read as stored.
"""
import re

DEFAULT_COUNTRY_CODE = "+91"
COUNTRY_CODE_RE = re.compile(r"^\+\d{1,4}$")
LANDLINE_CHARS_RE = re.compile(r"^[\d\s\-()+]+$")
MOBILE_SEPARATORS_RE = re.compile(r"[\s\-()]")
NEED_ONE_PHONE = "Enter a mobile or landline number"


def clean_country_code(value: str | None) -> str:
    code = (value or "").strip() or DEFAULT_COUNTRY_CODE
    if not COUNTRY_CODE_RE.match(code):
        raise ValueError("Country code must look like +91")
    return code


def clean_mobile(value: str | None, country_code: str | None) -> str | None:
    """Digits-only mobile number, or None when blank. Raises ValueError when invalid."""
    digits = MOBILE_SEPARATORS_RE.sub("", (value or "").strip())
    # DD-017 (BUG-03): only separators ("-", "( )") counts as blank, not as "digits only".
    if not digits:
        return None
    if not digits.isdigit():
        raise ValueError("Mobile number may contain digits only")
    code = clean_country_code(country_code)
    if code == "+91":
        if len(digits) != 10:
            raise ValueError("Indian mobile number must have exactly 10 digits")
    elif not 4 <= len(digits) <= 14:
        raise ValueError("Mobile number must have 4 to 14 digits")
    return digits


def clean_landline(value: str | None) -> str | None:
    """Trimmed landline, or None when blank. Raises ValueError when invalid."""
    raw = (value or "").strip()
    if not raw:
        return None
    digit_count = sum(ch.isdigit() for ch in raw)
    if not LANDLINE_CHARS_RE.match(raw) or not 6 <= digit_count <= 15:
        raise ValueError("Landline number must have 6 to 15 digits (spaces, - ( ) + allowed)")
    return raw


def check_contact_update(existing: dict, data: dict) -> dict:
    """Validate a partial enquiry edit against the stored row and return the cleaned edit.

    A mobile is checked against the merged country code and stored as digits with its code.
    The mobile-or-landline rule is checked on the merged row. A stored mobile that is not
    touched is never re-checked, so older free-text numbers stay editable around it.
    """
    data = dict(data)
    if "phone" in data or "phone_country_code" in data:
        code = clean_country_code(data.get("phone_country_code") or existing.get("phone_country_code"))
        phone = data["phone"] if "phone" in data else existing.get("phone")
        if "phone" not in data and phone and not existing.get("phone_country_code"):
            # An older free-text mobile has no code to replace: it must be re-entered.
            raise ValueError("Re-enter the mobile number together with its country code")
        data["phone"] = clean_mobile(phone, code)
        data["phone_country_code"] = code
    if "phone" in data or "landline_number" in data:
        phone = data["phone"] if "phone" in data else existing.get("phone")
        landline = data["landline_number"] if "landline_number" in data else existing.get("landline_number")
        if not (phone or "").strip() and not (landline or "").strip():
            raise ValueError(NEED_ONE_PHONE)
    return data


def display_mobile(phone: str | None, country_code: str | None) -> str:
    """'+91 9820000000' for new rows. Older rows (no code) show the stored text."""
    if not phone:
        return ""
    return f"{country_code} {phone}" if country_code else phone
