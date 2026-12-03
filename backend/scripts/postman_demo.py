"""The ordered Postman demo: enquiry -> ... -> final delivery.

Mirrors tests/test_e2e_enquiry_to_delivery.py. export_postman_collection.py puts
this folder first and checks that every route here exists in the OpenAPI schema,
so the demo can't drift from the API.

Before running it: migrate, create the first Admin with scripts/create_admin.py,
then set the adminEmail and adminPassword collection variables.
"""
import json
import re

DEMO_FOLDER = "Demo: Enquiry to Delivery"

DEMO_VARIABLES = {
    "adminEmail": "",
    "adminPassword": "",
    "demoPassword": "Demo-Pass-123",
    "demoManagerEmail": "demo.manager@example.com",
    "demoSalesEmail": "demo.sales@example.com",
    "demoStoreEmail": "demo.store@example.com",
    "demoStoreManagerEmail": "demo.storemanager@example.com",
    "adminToken": "", "managerToken": "", "salesToken": "", "storeToken": "", "storeManagerToken": "",
    "handsetCategoryId": "", "productId": "",
    "salesUserId": "", "sorItemId": "",
    "today": "", "followUpAt": "", "nextFollowUpAt": "", "deliveryDate": "",
}

TOKENS = {"Admin": "adminToken", "Sales Manager": "managerToken", "Sales": "salesToken", "Store Team": "storeToken",
          "Store Manager": "storeManagerToken"}

SET_DATES = [
    "const now = new Date();",
    "pm.collectionVariables.set('today', now.toISOString().slice(0, 10));",
    "pm.collectionVariables.set('followUpAt', new Date(now.getTime() + 3600e3).toISOString());",
    "pm.collectionVariables.set('nextFollowUpAt', new Date(now.getTime() + 2 * 86400e3).toISOString());",
    "pm.collectionVariables.set('deliveryDate', new Date(now.getTime() + 7 * 86400e3).toISOString().slice(0, 10));",
]


def _register(role, email_var):
    return {
        "name": f"Register {role} user (Admin)", "as": "Admin", "method": "POST", "path": "/api/v1/auth/register",
        "body": {"name": f"Demo {role}", "email": "{{" + email_var + "}}", "password": "{{demoPassword}}", "role": role},
        "expect": [201, 409],
        "description": "409 means the demo user already exists from an earlier run; that is fine.",
    }


def _login(role, email_var, password_var="demoPassword"):
    return {
        "name": f"Login as {role}", "as": None, "method": "POST", "path": "/api/v1/auth/login",
        "body": {"email": "{{" + email_var + "}}", "password": "{{" + password_var + "}}"},
        "capture": {TOKENS[role]: "access_token"},
    }


def _view_enquiry(status, why):
    return {
        "name": f"View enquiry ({status})", "as": "Sales", "method": "GET",
        "path": "/api/v1/enquiries/{enquiry_id}", "check": {"status": status}, "description": why,
    }


STEPS = [
    # -- Setup: one Admin (created by scripts/create_admin.py) creates the demo users.
    {**_login("Admin", "adminEmail", "adminPassword"), "prerequest": SET_DATES,
     "description": "Uses the adminEmail/adminPassword collection variables. Also sets the dates used later."},
    _register("Sales Manager", "demoManagerEmail"),
    _register("Sales", "demoSalesEmail"),
    _register("Store Team", "demoStoreEmail"),
    _register("Store Manager", "demoStoreManagerEmail"),
    _login("Sales Manager", "demoManagerEmail"),
    _login("Sales", "demoSalesEmail"),
    _login("Store Team", "demoStoreEmail"),
    _login("Store Manager", "demoStoreManagerEmail"),
    {"name": "Who am I (Sales) - store salesUserId", "as": "Sales", "method": "GET", "path": "/api/v1/auth/me",
     "capture": {"salesUserId": "user_id"}, "check": {"role": "Sales"}},

    # -- 1. Enquiry and assignment.
    {"name": "1. Create enquiry", "as": "Sales Manager", "method": "POST", "path": "/api/v1/enquiries/",
     "body": {"customer_name": "Acme Hospital", "company_name": "Acme Healthcare Pvt Ltd",
              "contact_person": "R. Mehta", "email": "purchase@acme.example.com", "phone_country_code": "+91", "phone": "98200 00000",
              "site_name": "Acme Andheri", "site_address": "Andheri East, Mumbai",
              "enquiry_type": "New Client", "enquiry_category": "Outright Sale",
              "requirement": "10 x walkie-talkie sets with chargers"},
     "expect": [201], "capture": {"enquiryId": "enquiry_id"}, "check": {"status": "New", "assigned_to_user_id": None},
     "description": "Unassigned, so it lands in the assignment queue and Admins/Managers are notified."},
    {"name": "2. Manager assigns enquiry to Sales", "as": "Sales Manager", "method": "PATCH",
     "path": "/api/v1/enquiries/{enquiry_id}/assign", "body": {"assigned_to_user_id": "{{salesUserId}}"},
     "check_vars": {"assigned_to_user_id": "salesUserId"},
     "description": "Records assignment history and notifies the Sales user."},

    # -- 2. Follow-up with outcome.
    {"name": "3. Schedule follow-up", "as": "Sales", "method": "POST", "path": "/api/v1/activities/",
     "body": {"enquiry_id": "{{enquiryId}}", "activity_type": "Follow-up",
              "title": "Call R. Mehta about requirement", "starts_at": "{{followUpAt}}"},
     "expect": [201], "capture": {"activityId": "activity_id"}, "check": {"status": "Scheduled"}},
    {"name": "3a. Follow-up outcome list", "as": "Sales", "method": "GET", "path": "/api/v1/activities/follow-up-outcomes",
     "description": "Admin-configurable outcomes (key follow_up_outcomes), each with a suggested next follow-up "
                    "in working days at 11:00 (DESIGN_DECISIONS.md DD-006)."},
    {"name": "4. Complete follow-up with outcome", "as": "Sales", "method": "POST",
     "path": "/api/v1/activities/{activity_id}/complete",
     "body": {"outcome": "Interested – quotation requested", "remarks": "Customer wants pricing for 10 sets",
              "next_follow_up_at": "{{nextFollowUpAt}}"},
     "check": {"status": "Completed"},
     "description": "The outcome must come from the list (PRD §7). The next date schedules the next Follow-up and "
                    "sets the enquiry's next_follow_up_at (DD-007)."},

    # -- 3. Quotation, approval, sent, Won.
    {"name": "5. Create quotation", "as": "Sales", "method": "POST", "path": "/api/v1/quotations/",
     "body": {"enquiry_id": "{{enquiryId}}", "category": "Outright Sale",
              "subject": "Supply of 10 walkie-talkie sets", "validity_days": 30, "tax_percent": 18,
              "freight": 500, "terms": ["Payment 100% against delivery"],
              "scope_clauses": ["Installation included"],
              "items": [{"description": "Walkie-talkie set with charger", "quantity": 10, "rate": 2500}]},
     "expect": [201], "capture": {"quotationId": "quotation_id"},
     "check": {"status": "Draft", "total_amount": 30090},
     "description": "10 x 2500 + 500 freight = 25500; 18% tax = 4590; total 30090."},
    _view_enquiry("Quotation in Progress", "Set automatically when the quotation was created "
                  "(DESIGN_DECISIONS.md DD-002). No step in this demo sets an enquiry status by hand."),
    {"name": "6. Submit quotation for approval", "as": "Sales", "method": "POST",
     "path": "/api/v1/quotations/{quotation_id}/status", "body": {"status": "Pending Approval", "notes": "Please approve"},
     "check": {"status": "Pending Approval", "approval_status": "Pending"},
     "description": "No approval rule matches, so approval is required. Managers are notified."},
    {"name": "6a. Sending before approval is refused (409)", "as": "Sales", "method": "POST",
     "path": "/api/v1/quotations/{quotation_id}/sent", "body": {"recipient": "purchase@acme.example.com"},
     "expect": [409]},
    {"name": "7. Manager approves quotation", "as": "Sales Manager", "method": "POST",
     "path": "/api/v1/quotations/{quotation_id}/approval", "body": {"decision": "Approved", "comments": "Pricing OK"},
     "check": {"approval_status": "Approved"}},
    {"name": "8. Mark quotation sent", "as": "Sales", "method": "POST", "path": "/api/v1/quotations/{quotation_id}/sent",
     "body": {"recipient": "purchase@acme.example.com", "channel": "Email", "notes": "Sent with datasheet"},
     "check": {"status": "Sent"},
     "description": "Moves the enquiry to Quotation Sent and schedules a follow-up 3 working days later (DD-007). "
                    "The notes appear in the quotation history."},
    {"name": "9. Customer response: Negotiation", "as": "Sales", "method": "POST",
     "path": "/api/v1/quotations/{quotation_id}/customer-response",
     "body": {"outcome": "Negotiation", "notes": "Asked for a better rate on chargers"},
     "check": {"quotation.status": "Under Negotiation"},
     "description": "Replaces the quotation follow-up with a negotiation follow-up (DD-009)."},
    {"name": "9a. Re-send quotation", "as": "Sales", "method": "POST", "path": "/api/v1/quotations/{quotation_id}/sent",
     "body": {"recipient": "purchase@acme.example.com", "channel": "WhatsApp", "notes": "Same rate, delivery in 7 days"},
     "check": {"status": "Sent"},
     "description": "Allowed without a new approval because nothing commercial changed (DD-004)."},
    {"name": "9b. Customer response: Won", "as": "Sales", "method": "POST",
     "path": "/api/v1/quotations/{quotation_id}/customer-response",
     "body": {"outcome": "Won", "notes": "Customer accepted by phone"},
     "check": {"quotation.status": "Won"}, "description": "Also moves the enquiry to Customer Confirmed."},
    {"name": "9c. Quotation history", "as": "Sales", "method": "GET", "path": "/api/v1/quotations/{quotation_id}/history",
     "description": "Draft -> Pending Approval -> Sent -> Under Negotiation -> Sent -> Won, with names and send notes."},
    _view_enquiry("Customer Confirmed", "Set automatically when the quotation was Won."),

    # -- 4. PO/WO and SOR.
    {"name": "10. Register PO", "as": "Sales", "method": "POST", "path": "/api/v1/orders/purchase-documents",
     "body": {"enquiry_id": "{{enquiryId}}", "quotation_id": "{{quotationId}}", "document_type": "PO",
              "document_number": "PO-ACME-001", "document_date": "{{today}}", "amount": "30090.00"},
     "expect": [201], "capture": {"purchaseDocumentId": "record_id"},
     "check": {"status": "Registered", "payload.amount_check.status": "matched"},
     "description": "The amount is compared with the quotation total. A mismatch is a warning only."},
    _view_enquiry("PO Sent", "Set automatically by PO/WO registration (DESIGN_DECISIONS.md DD-001)."),
    {"name": "11. Create SOR", "as": "Sales", "method": "POST", "path": "/api/v1/orders/sor",
     "body": {"enquiry_id": "{{enquiryId}}", "purchase_document_id": "{{purchaseDocumentId}}",
              "quotation_id": "{{quotationId}}", "notes": "Deliver to Andheri site\nCall R. Mehta on arrival",
              "delivery_date": "{{deliveryDate}}", "delivery_address": "Acme Andheri, Andheri East, Mumbai",
              "payment_terms": "100% against delivery",
              "items": [{"description": "Walkie-talkie set with charger", "quantity": 10, "rate": 2500}]},
     "expect": [201], "capture": {"sorId": "record_id", "sorItemId": "payload.items[0].item_id"},
     "check": {"status": "Pending Review", "payload.quotation_totals.total_amount": "30090.00"},
     "description": "Numbered SOR-YYYY-######. Delivery date and address are required. The quotation totals "
                    "are copied in, so Store sees both the basic value and the total incl. freight and GST."},
    _view_enquiry("Order Requested", "Set automatically by SOR creation (DD-001)."),

    # -- 5. Store review: full approval only.
    {"name": "12. Store review queue", "as": "Store Team", "method": "GET", "path": "/api/v1/orders/sor",
     "query": {"status": "Pending Review"}, "description": "The new SOR appears here."},
    {"name": "12a. Partial approval is refused (422)", "as": "Store Team", "method": "POST",
     "path": "/api/v1/orders/sor/{sor_id}/review", "body": {"decision": "Partially Approved"}, "expect": [422],
     "description": "Store approves the full SOR only (PRD §13)."},
    {"name": "13. Store approves SOR (full)", "as": "Store Team", "method": "POST",
     "path": "/api/v1/orders/sor/{sor_id}/review", "body": {"decision": "Approved", "remarks": "Stock available"},
     "check": {"status": "Approved"}, "description": "Notifies the Sales owner and Managers."},
    _view_enquiry("Won", "Set automatically by Store's full SOR approval (DD-001)."),

    # -- 6. Deliveries.
    {"name": "14. Record partial delivery (4 of 10)", "as": "Store Team", "method": "POST",
     "path": "/api/v1/orders/sor/{sor_id}/deliveries",
     "body": {"delivered_at": "{{today}}", "quantities": {"{{sorItemId}}": 4}, "remarks": "First lot"},
     "expect": [201], "check": {"status": "Partially Delivered"}},
    {"name": "15. Record final delivery (remaining 6)", "as": "Store Team", "method": "POST",
     "path": "/api/v1/orders/sor/{sor_id}/deliveries",
     "body": {"delivered_at": "{{today}}", "quantities": {"{{sorItemId}}": 6}, "remarks": "Final lot"},
     "expect": [201], "check": {"status": "Delivered"}},
    {"name": "16. SOR audit trail", "as": "Sales", "method": "GET", "path": "/api/v1/orders/{record_id}/history",
     "path_vars": {"record_id": "sorId"},
     "description": "created -> sor_reviewed -> delivery_recorded x2, each with before/after snapshots."},
    {"name": "17. Enquiry status history", "as": "Sales", "method": "GET",
     "path": "/api/v1/enquiries/{enquiry_id}/status-history",
     "description": "Every status change from New to Won, with previous/new status, actor, time, reason and "
                    "source (DD-003). View the enquiry to see its won_at date."},

    # -- 7. Product master (DD-010): Store Manager and Admin only.
    {"name": "18. Product categories (Store Manager)", "as": "Store Manager", "method": "GET",
     "path": "/api/v1/products/categories",
     "capture": {"handsetCategoryId": "find(c => c.name === 'Handset').category_id"}},
    {"name": "18a. Sales cannot create products (403)", "as": "Sales", "method": "POST", "path": "/api/v1/products",
     "body": {"category_id": "{{handsetCategoryId}}", "brand": "Kenwood", "model_number": "DEMO-K90T",
              "name": "Kenwood K90T (demo)"}, "expect": [403],
     "description": "Products are managed only by Store Manager and Admin (DD-010)."},
    {"name": "19. Store Manager creates a product", "as": "Store Manager", "method": "POST", "path": "/api/v1/products",
     "body": {"category_id": "{{handsetCategoryId}}", "brand": "Kenwood", "model_number": "DEMO-K90T",
              "name": "Kenwood K90T (demo)", "sale_price": 12500, "rental_price": 900},
     "expect": [201, 409], "capture": {"productId": "product_id"},
     "description": "409 means the demo product exists from an earlier run (unique brand + model number)."},
    {"name": "20. Search products", "as": "Store Manager", "method": "GET", "path": "/api/v1/products",
     "query": {"q": "DEMO-K90T"},
     "description": "Search on brand / model / name / code, with category, active and price_missing filters."},
    {"name": "21. Sales searches products for a quotation", "as": "Sales", "method": "GET",
     "path": "/api/v1/products/search", "query": {"q": "DEMO-K9", "category_id": "{{handsetCategoryId}}", "limit": "10"},
     "description": "Phase 2 picker search: active products only, model-number prefix matches first. "
                    "Quotation items may then carry product_id."},

    # -- 7. Multi-part quotation (DD-014): Part A Outright accessories, Part B Rental.
    {"name": "22. My contact numbers", "as": "Sales", "method": "PATCH", "path": "/api/v1/auth/me",
     "body": {"mobile": "8108100693", "tel": "+91 22 27895038 / 39"}, "check": {"mobile": "8108100693"},
     "description": "Printed under the sender's name in the quotation closing block and the email signature."},
    {"name": "23. Part note presets", "as": "Sales", "method": "GET", "path": "/api/v1/quotations/part-note-presets",
     "description": "Notes offered under a part, by sale type (Admin configuration key quotation.part_note_presets)."},
    {"name": "24. Create enquiry for a two-part offer", "as": "Sales Manager", "method": "POST",
     "path": "/api/v1/enquiries/",
     "body": {"customer_name": "Zen Atlantis", "company_name": "Zen Atlantis", "phone_country_code": "+91", "phone": "98200 11111", "email": "buyer@example.com",
              "enquiry_type": "New Client", "enquiry_category": "Rental",
              "requirement": "Walkie-talkie, Base Station & Amplifier and its accessories"},
     "expect": [201], "capture": {"partsEnquiryId": "enquiry_id"}},
    {"name": "24a. Assign it to Sales", "as": "Sales Manager", "method": "PATCH",
     "path": "/api/v1/enquiries/{enquiry_id}/assign", "path_vars": {"enquiry_id": "partsEnquiryId"},
     "body": {"assigned_to_user_id": "{{salesUserId}}"}},
    {"name": "25. Create two-part quotation", "as": "Sales", "method": "POST", "path": "/api/v1/quotations/",
     "body": {"enquiry_id": "{{partsEnquiryId}}",
              "subject": "Offer for Walkie-talkie, Base Station & Amplifier and its accessories",
              "parts": [
                  {"category": "Outright Sale",
                   "title": "Outright offer for accessories of Public Mobile Radio Trunking System",
                   "groups": [{"group_no": 1, "title": "Base Station items"},
                              {"group_no": 2, "title": "Amplifier items"}],
                   "items": [
                       {"description": "Antenna for Base Station", "quantity": 1, "rate": 4200, "group_no": 1,
                        "hsn_code": "852560111",
                        "remark": "You need to buy these items because these items cannot be reused."},
                       {"description": "Installation charges for Amplifier", "quantity": 2, "rate": 10000,
                        "group_no": 2, "sac_code": "998716"}]},
                  {"category": "Rental", "title": "Rental offer for Walkie-talkie and Amplifier",
                   "note": "Please note that the above offer is for Rental only.",
                   "items": [
                       {"description": "Rental Charges for Walkie-talkie", "quantity": 2, "rate": 900,
                        "duration": 12, "sac_code": "997316"},
                       {"description": "Rental Charges for Special Amplifier", "quantity": 2, "rate": 3000,
                        "duration": 12, "sac_code": "997316", "locations_title": "Locations of Amplifier:",
                        "locations": ["Basement 1 = 01 No.", "Terrace = 01 No."]}]}]},
     "expect": [201], "capture": {"partsQuotationId": "quotation_id"},
     "check": {"total_amount": 139004},
     "description": "Part A: 24200 + 18% = 28556 (prints only its Total Basic Amount). "
                    "Part B: 93600 + 18% = 110448. The quotation total is the sum, 139004."},
]


def _js(value):
    return json.dumps(value)


def _url(step):
    def replace(match):
        key = match.group(1)
        default = {"enquiry_id": "enquiryId", "activity_id": "activityId",
                   "quotation_id": "quotationId", "sor_id": "sorId"}.get(key, key)
        return "{{" + step.get("path_vars", {}).get(key, default) + "}}"
    path = re.sub(r"\{([^}]+)\}", replace, step["path"])
    url = {"raw": "{{baseUrl}}" + path, "host": ["{{baseUrl}}"], "path": path.strip("/").split("/")}
    if step.get("query"):
        url["query"] = [{"key": k, "value": v} for k, v in step["query"].items()]
        url["raw"] += "?" + "&".join(f"{k}={v}" for k, v in step["query"].items())
    return url


def _tests(step):
    expect = step.get("expect", [200])
    lines = [f"pm.test('HTTP {' or '.join(map(str, expect))}', () => pm.expect({_js(expect)}).to.include(pm.response.code));"]
    if expect[0] < 300 and (step.get("capture") or step.get("check") or step.get("check_vars")):
        lines.append("const data = pm.response.code < 300 ? pm.response.json() : {};")
        for variable, field in step.get("capture", {}).items():
            lines.append(f"if (pm.response.code < 300) pm.collectionVariables.set({_js(variable)}, data.{field});")
        for field, value in step.get("check", {}).items():
            lines.append(f"pm.test({_js(f'{field} is {value}')}, () => pm.expect(data.{field}).to.eql({_js(value)}));")
        for field, variable in step.get("check_vars", {}).items():
            lines.append(f"pm.test({_js(f'{field} is {{{{{variable}}}}}')}, () => "
                         f"pm.expect(data.{field}).to.eql(pm.collectionVariables.get({_js(variable)})));")
    return lines


def _item(step):
    request = {"method": step["method"], "header": [{"key": "Accept", "value": "application/json"}], "url": _url(step)}
    if step.get("as"):
        request["auth"] = {"type": "bearer", "bearer": [{"key": "token", "value": "{{" + TOKENS[step["as"]] + "}}", "type": "string"}]}
    else:
        request["auth"] = {"type": "noauth"}
    if "body" in step:
        request["header"].append({"key": "Content-Type", "value": "application/json"})
        request["body"] = {"mode": "raw", "raw": json.dumps(step["body"], indent=2), "options": {"raw": {"language": "json"}}}
    as_role = f"As {step['as']}." if step.get("as") else "No token needed."
    request["description"] = " ".join(part for part in (as_role, step.get("description")) if part)
    events = [{"listen": "test", "script": {"type": "text/javascript", "exec": _tests(step)}}]
    if step.get("prerequest"):
        events.insert(0, {"listen": "prerequest", "script": {"type": "text/javascript", "exec": step["prerequest"]}})
    return {"name": step["name"], "event": events, "request": request}


def demo_folder(spec):
    """Return the demo folder, after checking each route exists in the OpenAPI spec."""
    for step in STEPS:
        if step["method"].lower() not in spec["paths"].get(step["path"], {}):
            raise SystemExit(f"Demo step {step['name']!r}: {step['method']} {step['path']} is not in the API")
    return {
        "name": DEMO_FOLDER,
        "description": ("Run top to bottom (Collection Runner, or one request at a time) to demo the sales-to-delivery "
                        "flow. Each request authenticates as the role named in its description. Before the first run: "
                        "python scripts/migrate.py, then python scripts/create_admin.py, then set the adminEmail and "
                        "adminPassword collection variables. Re-running is safe: existing demo users give 409 on "
                        "register, and each run creates a new enquiry. Mirrors tests/test_e2e_enquiry_to_delivery.py."),
        "item": [_item(step) for step in STEPS],
    }
