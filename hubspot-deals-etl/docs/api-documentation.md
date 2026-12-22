# Service API

Base URL http://localhost:5200. Use a Bearer SERVICE_API_KEY for scan and result
endpoints (distinct from the HubSpot token, which is configured privately in
the environment). Swagger UI: /docs/; schema: /openapi.json.

| Method | Path | Response |
|---|---|---|
| GET | /health | 200 service and database reachable, 503 otherwise |
| POST | /api/v1/scan/start | 202 scan state; body {"scan_id":"UUID"} |
| GET | /api/v1/scan/{scan_id}/status | 200 running/completed/failed/interrupted |
| GET | /api/v1/results/{scan_id}/result | 200 database rows, count and mode; limit/offset supported |

Unauthorized requests return 401, missing scan returns 404, concurrent scans or
incomplete result requests return 409, invalid payload returns 422, missing
live token returns 503. Resume a failed or interrupted scan with the same UUID.
Completed scans are not reloaded. One configured tenant per instance.
