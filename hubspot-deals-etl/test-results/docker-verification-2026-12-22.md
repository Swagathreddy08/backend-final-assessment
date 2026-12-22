# Docker verification — 22 December 2026

Verified source commit: `71f83172ef400eb826f8cddd0caed66e76c8f708`

[GitHub Actions evidence (run 50991029892)](https://github.com/Swagathreddy08/backend-final-assessment/actions/runs/50991029892)

| Check | Observed result |
|---|---|
| Seven HubSpot unit tests | Passed |
| Docker build and startup | Passed |
| PostgreSQL 16 health | Healthy |
| API health, OpenAPI schema and Swagger URL | Passed |
| DLT two-page synthetic extraction to PostgreSQL | Passed |
| Five fixture IDs and amounts retrieved from database via API | Passed |
| Repeated completed scan | Idempotent |
| Restart API and retrieve persisted results | Passed |
| Official generator at pinned source revision | Scaffold created successfully |
| Test container shutdown | Passed |

The five rows are synthetic fixtures: `fixture-1` through `fixture-5`, not live HubSpot records. The test asserted amounts 5,000, 25,000, 50,000, 75,000 and 100,000.

## Outstanding

A real dedicated HubSpot developer test account and an authorized read-only private-app token are required for live verification. No live credentials were used and no live deal IDs or assessment score are claimed. The original FastAPI web adapter is separate from the generator-produced Flask scaffold, while the repository's original Django application remains intact. No claim of live interrupted-load resume, production multi-tenant deployment, or official assessment completion is made.
