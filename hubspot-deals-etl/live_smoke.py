"""Verify live HubSpot API extraction through DLT and PostgreSQL, without logging CRM data."""
import os
import time
from decimal import Decimal
from smoke_client import request

SCAN = "e19814ea-e721-42e7-b76c-38fce03d586f"

assert request("/health") == {"status": "ok", "mode": "live"}
assert "/api/v1/scan/start" in request("/openapi.json")["paths"]
request("/api/v1/scan/start", {"scan_id": SCAN})
for _ in range(150):
    state = request(f"/api/v1/scan/{SCAN}/status")
    if state["status"] != "running":
        break
    time.sleep(2)
assert state["status"] == "completed", "Live extraction did not complete"
data = request(f"/api/v1/results/{SCAN}/result")
assert data["mode"] == "live"
assert data["count"] == int(os.getenv("EXPECTED_DEALS", "5")), "Unexpected deal count"
rows = data["results"]
assert len(rows) == data["count"], "Unexpected result size"
assert len({row["id"] for row in rows}) == data["count"], "Duplicate deal IDs"
assert all(str(row["id"]).isdigit() for row in rows), "Non-live deal IDs"
assert all(row["dealname"] and row["dealstage"] for row in rows), "Missing required fields"
assert all(Decimal(str(row["amount"])) >= 0 for row in rows), "Invalid deal amount"
assert request("/api/v1/scan/start", {"scan_id": SCAN})["status"] == "completed"
print(f"PASS: live extraction, {data['count']} unique HubSpot deals loaded to PostgreSQL; completed scan idempotent.")
