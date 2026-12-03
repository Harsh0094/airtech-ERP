"""Build an organized Postman collection from the running API's OpenAPI schema.

The first folder is the ordered sales-to-delivery demo defined in postman_demo.py.
Use --offline to read the schema from app.main without a running server.
"""
from pathlib import Path
import argparse
import json
import os
import re
import sys
import urllib.request

from postman_demo import DEMO_FOLDER, DEMO_VARIABLES, demo_folder

ROOT = Path(__file__).resolve().parents[1]
SPEC_URL = "http://127.0.0.1:8000/openapi.json"
OUTPUT = ROOT / "postman" / "Airtech_ERP_API.postman_collection.json"
ORDER = ["Health", "Authentication", "Customers", "Sales Enquiries", "Sales Quotations",
         "Sales Orders", "Sales Activities", "Notifications", "Dashboards", "Sales Reports",
         "Sales Configuration", "Attachments", "Products", "Accessories", "Kits", "Quotation Terms"]
VARS = {
    "customer_id": "customerId", "enquiry_id": "enquiryId", "quotation_id": "quotationId",
    "purchase_document_id": "purchaseDocumentId", "previous_sor_id": "sorId",
    "sor_id": "sorId", "change_request_id": "changeRequestId", "activity_id": "activityId",
    "record_id": "recordId", "notification_id": "notificationId", "rule_id": "approvalRuleId",
    "assigned_to_user_id": "assignedUserId",
    "accessory_id": "accessoryId", "kit_id": "kitId",
}


def resolve(schema, schemas):
    if "$ref" in schema:
        return schemas.get(schema["$ref"].rsplit("/", 1)[-1], {})
    return schema


def sample(schema, name, schemas, depth=0):
    if depth > 5:
        return None
    schema = resolve(schema, schemas)
    if "anyOf" in schema:
        candidates = [part for part in schema["anyOf"] if part.get("type") != "null"]
        schema = resolve(candidates[0], schemas) if candidates else {"type": "string"}
    if "oneOf" in schema:
        schema = resolve(schema["oneOf"][0], schemas)
    if name in VARS:
        return "{{" + VARS[name] + "}}"
    if "default" in schema:
        return schema["default"]
    if schema.get("enum"):
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        return {key: sample(prop, key, schemas, depth + 1)
                for key, prop in schema.get("properties", {}).items()}
    if kind == "array":
        return [sample(schema.get("items", {}), name.rstrip("s"), schemas, depth + 1)]
    fmt = schema.get("format")
    if fmt == "uuid":
        return "{{" + VARS.get(name, "testId") + "}}"
    if fmt == "email":
        return "{{testEmail}}"
    if fmt == "date-time":
        return "2026-11-30T10:00:00+05:30"
    if fmt == "date":
        return "2026-11-30"
    if kind == "integer":
        return schema.get("minimum", 1)
    if kind == "number":
        return schema.get("minimum", 1)
    if kind == "boolean":
        return True
    if kind == "string":
        if name == "password":
            return "{{testPassword}}"
        if name in ("email", "recipient"):
            return "{{testEmail}}"
        if name == "phone":
            return "+15550001111"
        return "Postman test"
    return None


def postman_path(path):
    def replace(match):
        key = match.group(1)
        return "{{" + VARS.get(key, key) + "}}"
    return re.sub(r"\{([^}]+)\}", replace, path)


def capture(path, method):
    if method.lower() != "post":
        return None
    for suffix, field, var in [
        ("/auth/register", "user_id", "registeredUserId"),
        ("/customers/", "customer_id", "customerId"),
        ("/enquiries/", "enquiry_id", "enquiryId"),
        ("/quotations/", "quotation_id", "quotationId"),
        ("/orders/purchase-documents", "record_id", "purchaseDocumentId"),
        ("/orders/sor", "record_id", "sorId"),
        ("/orders/change-requests", "record_id", "changeRequestId"),
        ("/activities/", "activity_id", "activityId"),
    ]:
        if path.startswith("/api/v1" + suffix):
            return field, var
    return None


def load_spec(offline):
    if not offline:
        with urllib.request.urlopen(SPEC_URL, timeout=5) as response:
            return json.load(response)
    # Build the schema from the app itself: no server or database needed.
    os.environ["DATABASE_URL"] = ""
    os.environ.setdefault("JWT_SECRET_KEY", "openapi-export-only")
    sys.path.insert(0, str(ROOT))
    from app.main import app
    return app.openapi()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true",
                        help="build the OpenAPI schema from app.main instead of the running API")
    spec = load_spec(parser.parse_args().offline)
    schemas = spec.get("components", {}).get("schemas", {})
    groups = {}
    for path, operations in spec["paths"].items():
        for method, operation in operations.items():
            method = method.lower()
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            tag = (operation.get("tags") or ["Other"])[0]
            params = [{"key": p["name"], "value": "", "disabled": True}
                      for p in operation.get("parameters", []) if p.get("in") == "query"]
            raw_url = "{{baseUrl}}" + postman_path(path)
            if params:
                raw_url += "?" + "&".join(p["key"] + "={{" + p["key"] + "}}" for p in params)
            request = {"method": method.upper(), "header": [{"key": "Accept", "value": "application/json"}],
                       "url": {"raw": raw_url, "host": ["{{baseUrl}}"], "path": postman_path(path).strip("/").split("/")}}
            if params:
                request["url"]["query"] = params
            content = operation.get("requestBody", {}).get("content", {})
            if "application/json" in content:
                schema = content["application/json"].get("schema", {})
                request["header"].append({"key": "Content-Type", "value": "application/json"})
                request["body"] = {"mode": "raw", "raw": json.dumps(sample(schema, "body", schemas), indent=2),
                                   "options": {"raw": {"language": "json"}}}
            elif "multipart/form-data" in content:
                request["body"] = {"mode": "formdata", "formdata": [{"key": "file", "type": "file", "src": ""}]}
            item = {"name": operation.get("summary") or f"{method.upper()} {path}", "request": request}
            cap = capture(path, method)
            if cap:
                field, variable = cap
                item["event"] = [{"listen": "test", "script": {"type": "text/javascript", "exec": [
                    "if (pm.response.code >= 200 && pm.response.code < 300) {",
                    "  const data = pm.response.json();",
                    f"  if (data.{field}) pm.collectionVariables.set('{variable}', data.{field});",
                    "}",
                ]}}]
            groups.setdefault(tag, []).append((path, method, item))

    folders = [demo_folder(spec)]
    tags = ORDER + sorted(set(groups) - set(ORDER))
    for tag in tags:
        requests = groups.get(tag, [])
        if requests:
            requests.sort(key=lambda entry: (entry[0], entry[1]))
            folders.append({"name": tag, "item": [entry[2] for entry in requests]})
    collection = {
        "info": {"name": "Airtech ERP API", "description": "Start with the folder \"" + DEMO_FOLDER + "\": run it top to bottom to demo the whole sales-to-delivery flow. The other folders hold every route, organized by OpenAPI tag. Fill accessToken with a token from /auth/login. Create requests store generated record IDs in collection variables.",
                 "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
        "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{accessToken}}", "type": "string"}]},
        "variable": [{"key": "baseUrl", "value": "http://127.0.0.1:8000"},
                     {"key": "accessToken", "value": ""}, {"key": "testEmail", "value": ""},
                     {"key": "testPassword", "value": ""},
                     *[{"key": value, "value": ""} for value in sorted(set(VARS.values()))],
                     *[{"key": key, "value": value} for key, value in DEMO_VARIABLES.items()
                       if key not in set(VARS.values())]],
        "item": folders,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(collection, indent=2), encoding="utf-8")
    count = sum(len(folder["item"]) for folder in folders[1:])
    print(f"Demo steps: {len(folders[0]['item'])}")
    print(f"Wrote {OUTPUT}")
    print(f"Folders: {len(folders)}; requests: {count}")


if __name__ == "__main__":
    main()
