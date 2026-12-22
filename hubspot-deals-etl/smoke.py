"""Exercise the HTTP service, real DLT load and PostgreSQL results in fixture mode."""
import json
import os
import time
from urllib.request import Request, urlopen
from uuid import UUID

BASE = "http://localhost:"+os.getenv("PORT","5200")
SCAN = str(UUID("d10d7c35-c841-4e4f-8c07-933bc7e70a44"))
def request(path, body=None):
    req = Request(BASE+path, data=json.dumps(body).encode() if body else None,
                  headers={"Authorization":"Bearer "+os.environ["SERVICE_API_KEY"],"Content-Type":"application/json"})
    with urlopen(req,timeout=15) as response:
        return json.load(response)
assert request("/health") == {"status":"ok","mode":"fixture"}
assert "/api/v1/scan/start" in request("/openapi.json")["paths"]
with urlopen(BASE+"/docs/",timeout=10) as r:
    assert r.status == 200
request("/api/v1/scan/start",{"scan_id":SCAN})
for _ in range(120):
    state = request(f"/api/v1/scan/{SCAN}/status")
    if state["status"] != "running":
        break
    time.sleep(2)
assert state["status"] == "completed",state
data = request(f"/api/v1/results/{SCAN}/result")
assert data["mode"] == "fixture"
assert data["count"] == 5
assert sorted(float(row["amount"]) for row in data["results"]) == [5000,25000,50000,75000,100000]
assert {row["id"] for row in data["results"]} == {f"fixture-{i}" for i in range(1,6)}
print("PASS: fixture mode; real PostgreSQL records, 5 synthetic deals, both pages, health and Swagger.")
assert request("/api/v1/scan/start",{"scan_id":SCAN})["status"] == "completed"
print("PASS: repeated completed scan is idempotent.")
