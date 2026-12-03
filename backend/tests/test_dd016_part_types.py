"""DD-016 rule 7: part types (Accessories (Outright), AMC labels), own T&C flag, 26 parts."""
import pytest
from pydantic import ValidationError

from app.modules.quotation_terms import engine
from app.modules.quotation_terms.schemas import MasterTermIn, TermsPreviewIn
from app.modules.quotations import parts
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationCreate
from tests.conftest import FakeResult
from tests.test_quotation_terms import MasterDB, clause

ACC = "Accessories (Outright)"
ENQ = "e3000000-0000-4000-8000-000000000001"

MASTER = [
    clause("Delivery", "Delivery within 4 weeks.", 10, "applicable_outright_sale", "applicable_accessories"),
    clause("Radio warranty", "Warranty 12 months on radios.", 20, "applicable_outright_sale"),
    clause("Accessory warranty", "Accessories carry 6 months warranty.", 30, "applicable_accessories"),
    clause("Rent", "Rent is payable monthly.", 10, "applicable_rental"),
]


def test_accessories_part_takes_its_own_clauses_with_advance_last():
    db = MasterDB(MASTER)
    terms = [t["text"] for t in engine.build_quotation_terms(db, ACC, billing_terms="On delivery")]
    assert terms == ["Delivery within 4 weeks.", "Accessories carry 6 months warranty.",
                     "Billing: On delivery.", "Payment: Advance."]
    assert "applicable_accessories IS TRUE" in db.master_queries()[0]


def test_outright_sale_clauses_are_unchanged():
    terms = [t["text"] for t in engine.build_quotation_terms(MasterDB(MASTER), "Outright Sale")]
    assert terms == ["Delivery within 4 weeks.", "Warranty 12 months on radios.", "Payment: Advance."]


def test_accessories_flag_is_a_master_column_and_preview_category():
    assert "applicable_accessories" in engine.APPLICABILITY_COLUMNS
    assert engine.category_field(ACC) == "applicable_accessories"
    assert MasterTermIn(term_name="x", term_text="y", applicable_accessories=True).applicable_accessories
    TermsPreviewIn(category=ACC)


def test_admin_saves_the_accessories_flag(client_as, fake_db):
    body = {"term_name": "Acc warranty", "term_text": "6 months.", "applicable_accessories": True}
    assert client_as("Admin").post("/api/v1/quotation-terms/master", json=body).status_code == 201
    insert = next(p for s, p in fake_db.statements if "INSERT INTO master_quotation_terms" in s)
    assert insert["applicable_accessories"] is True and insert["applicable_outright_sale"] is False


@pytest.mark.parametrize("category, outright", [
    ("Outright Sale", True), (ACC, True), (" accessories (outright) ", True),
    ("Rental", False), ("CAMC", False), ("NAMC", False), ("Airtime/Frequency", False), (None, False)])
def test_is_outright(category, outright):
    assert parts.is_outright(category) is outright
    assert engine.payment_last(category) is outright
    assert parts.default_show_tax(category) is (not outright)


def test_accessories_part_carries_no_deposit():
    items = [{"product_id": None, "quantity": 2}]
    deposit, computed, overridden = quotation_service._part_deposit(None, ACC, {"security_deposit": 5000}, items, None)
    assert deposit == 0 and computed is None and overridden is False


def _part(category, n):
    return {"category": category, "title": f"Part {n}", "items": [{"description": "x", "quantity": 1, "rate": 1}]}


def test_up_to_26_parts_lettered_a_to_z():
    QuotationCreate(enquiry_id=ENQ, subject="s", parts=[_part(ACC, n) for n in range(26)])
    with pytest.raises(ValidationError):
        QuotationCreate(enquiry_id=ENQ, subject="s", parts=[_part("Rental", n) for n in range(27)])
    assert parts.letter(1) == "A" and parts.letter(9) == "I" and parts.letter(26) == "Z"


def test_accessories_is_not_an_enquiry_category():
    from app.modules.enquiries.schemas import EnquiryCategory
    from typing import get_args
    assert ACC not in get_args(EnquiryCategory)


class RuleDB:
    def __init__(self, rules):
        self.rules = rules

    def execute(self, statement, params=None):
        return FakeResult(self.rules)


def test_approval_rule_for_accessories_matches_any_part():
    rule = {"rule_id": "r1", "categories": [ACC], "customer_ids": [], "minimum_amount": None,
            "maximum_amount": None}
    quote = {"total_amount": 100, "parts": [{"category": "Rental"}, {"category": ACC}]}
    assert quotation_service._approval_rule_for(RuleDB([rule]), quote)["rule_id"] == "r1"
    assert quotation_service._approval_rule_for(RuleDB([rule]), {**quote, "parts": [{"category": "Rental"}]}) is None
