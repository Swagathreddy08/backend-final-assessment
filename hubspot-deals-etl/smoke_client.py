"""HTTP client for integration smoke tests."""
import json
import os
from urllib.request import Request, urlopen

BASE = "http://localhost:" + os.getenv("PORT", "5200")

def request(path, body=None):
    req = Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                  headers={"Authorization": "Bearer " + os.environ["SERVICE_API_KEY"],
                           "Content-Type": "application/json"})
    with urlopen(req, timeout=30) as response:
        return json.load(response)
