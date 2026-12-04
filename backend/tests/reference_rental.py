"""A quotation with the same content as the reference Rental format (docs/reference/formate,
git-ignored): 2 rental lines with notes and locations, 13 terms, the standard rental scope
with the full 26-row damage table. The customer is a neutral placeholder."""
from app.modules.quotations import parts, scope

CUSTOMER = "Sample Residency"

ITEMS = [
    {"description": "Walkie-talkie / Handheld Radio, along with Battery, Antenna, Charger Adaptor, Charger Tray",
     "quantity": 10, "unit": "Nos", "rate": 1350, "duration": 3, "sac_code": "997316",
     "note": "Rs.1,200.00 towards rental charges of walkie-talkie + Rs.150.00 towards damages charges "
             "of walkie-talkie."},
    {"description": "Amplifier along with N-male Connectors, T-Connectors, Low Loss RF Cable, 7.5 DB Antennas "
                    "& power Supply etc", "quantity": 3, "unit": "Nos", "rate": 4000, "duration": 3,
     "sac_code": "997316", "locations_title": "Location of Amplifiers:",
     "locations": ["• G Tower for Customer Lift.", "- H Tower for Customer Lift.", "LG Floor Tower G & H."],
     "note": "Note: Rs.3,850.00 towards rental charges of amplifier + Rs.150.00 towards damages charges "
             "of amplifier."},
]

TERMS = [
    "The Work order would be in favour of Airtech Solutions India Private Limited., C-509, Groma House, "
    "Plot No.14C, Sector-19, Vashi, Navi Mumbai-400703.",
    "Best Possible Delivery Period: Ex-stock.",
    "Billing: Beginning of month.",
    "Payment: within 07 days from the date of submission of Tax Invoice.",
    "GST: @18% or at actual.",
    "The preventive maintenance of rental equipment's would be done at Half Yearly basis or as & when Owner "
    "feels necessary. The preventive maintenance report will not be a part of Tax Invoice, because it is a "
    "Rental agreement.",
    "Civil Work & Electric Work will be in the scope of end user.",
    "Validity of Offer: This offer is valid for 30 days, from the date of this offer.",
    "Note: Kindly read the scope of work before releasing the work order and same to be signed by both the "
    "parties before starting the installation work.",
    "Airtech Solutions India Private Limited reserves the right to discontinue services at any time after the "
    "due date if payment is not received on or before the due date.",
    "For resumption of services, reconnection charges of Rs. 300/- per unit shall be applicable, in addition "
    "to surcharge charges for delayed payment.",
    "Interest on overdue payments shall be charged at the rate of 21% per annum beyond the due date.",
    "We are registered under the MSME Act, 2006, and our Udyam Registration Number is UDYAM-MH-33-0069495.",
]

BODY = ("Dear Sir,\n\nGreetings from Airtech Solutions.\n\nThis is with reference to your discussion with "
        "Mr. Ravi Kumar, regarding your requirement for\nWalkie-talkie & Amplifier (Including Damages). The "
        "quotation for the same is furnished below for your\nkind consideration:")


def raw_quote():
    """The quotation as service.get_quotation returns it (before the PDF adapter)."""
    items = [dict(i) for i in ITEMS]
    for item, sr in zip(items, parts.item_numbers(items)):
        item["sr"] = sr
    totals = parts.part_totals(items, 0, 18, 0)
    clauses = scope.default_rental_clauses(CUSTOMER)
    part = {"part_id": "p1", "position": 1, "letter": "A", "category": "Rental", "title": None,
            "show_tax": True, "note": None, "groups": [], "tax_percent": 18, "freight": 0,
            "security_deposit": 0, **totals, "terms": list(TERMS), "scope_clauses": clauses,
            "scope_subtitle": "RENTAL EQUIPMENT", "items": items}
    return {
        "quotation_id": "q-ref", "quotation_number": "QT-202612-REF001", "revision": 1, "category": "Rental",
        "subject": "Rental offer for Public Mobile Radio Trunking Walkie-talkie & Amplifier (Including Damages).",
        "requirement": "Walkie-talkie & Amplifier (Including Damages)", "tax_type": "GST", "tax_percent": 18,
        "company_name": CUSTOMER, "customer_company": CUSTOMER, "customer_name": CUSTOMER,
        "customer_address": "Thane", "contact_person": "", "contact_designation": "", "site_name": "",
        "site_address": "", "created_at": "2026-12-01T06:00:00+00:00", "revision_number": 1,
        "body_text": BODY, "terms": list(TERMS), "master_terms_snapshot": list(TERMS),
        "scope_clauses": [], "scope_subtitle": None, "items": items, "parts": [part],
        "sender_name": "Prince Bajwa", "sender_mobile": "8108100693", "sender_tel": "+91 22 27895038 / 39",
        **{k: totals[k] for k in totals},
    }
