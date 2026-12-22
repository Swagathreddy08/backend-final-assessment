# HubSpot Deals ETL integration

Two verified HTTP adapters share the same HubSpot API, DLT and PostgreSQL extraction core.
The root Django project is independent and unchanged. For the assessment's generator
workflow, use the reproducible **generated Flask service** first. The earlier FastAPI
adapter remains available for comparison.

## Generate the assessment service

From the repository root:

```sh
python hubspot-deals-etl/generate_service.py --output ../hubspot-deals-generated
cd ../hubspot-deals-generated
cp .env.example .env
```

Edit .env with unique development credentials. Set HUBSPOT_MODE=fixture for a local
test (no HubSpot token), or live for the dedicated HubSpot test account. Then run:

```sh
docker compose up -d --build --wait
curl http://localhost:5200/health
```

The script clones and runs the pinned official DLT generator using the supplied
configuration (hubspot-deals-etl, hubspot_deals, ports 5200/5201/5202). It updates
the generated documentation, services, app entry point and Docker definitions.
The Flask-RESTX runtime exposes Swagger at /docs/ and a Swagger 2.0 schema
at /openapi.json. The generated directory retains provenance information and
template files for structure review; only the reviewed runtime files enter the
Docker image. This is a customized generator output, not the unchanged upstream
Flask application. The lab service is single tenant and single worker.

The [generated fixture workflow](https://github.com/Swagathreddy08/backend-final-assessment/actions/runs/51057407259)
passed. For the generated variant, see the [CI workflow](../.github/workflows/hubspot-generated.yml).
Use PORT=5201 or PORT=5202 with separately named Compose projects for isolated
staging or production-port demonstrations; these are not production deployments.

## Existing FastAPI Docker setup

Copy .env.example to .env. Set a unique POSTGRES_PASSWORD and SERVICE_API_KEY.
For live mode, set HUBSPOT_MODE=live, HUBSPOT_ACCESS_TOKEN to a read-only private
app token from a dedicated HubSpot developer test account, and TENANT_ID to the
test tenant. Never commit .env or expose tokens in screenshots.

Run:
    docker compose up -d --build --wait
    curl http://localhost:5200/health

Open http://localhost:5200/docs/ and authorize with SERVICE_API_KEY (Bearer).
Create a scan with POST /api/v1/scan/start and a fresh UUID in scan_id. Poll
GET /api/v1/scan/{scan_id}/status and retrieve results using
GET /api/v1/results/{scan_id}/result. Reissue the same UUID after failure or
interruption to resume the durable checkpoint. Reissuing a completed scan is
idempotent. Each scan has a separate PostgreSQL dataset and DLT pipeline;
one process and one configured tenant only. This design deliberately does
not claim production-scale multi-tenant authentication or cancellation.

For a real assessment run, seed five fictional deals in the HubSpot test
account, record the actual deal IDs, and compare each deal against the returned
database rows. Use a new scan ID, and never use production CRM records.

## Verification

The Docker smoke test is explicit synthetic fixture mode; it exercises two
pages and real DLT PostgreSQL loads, then confirms five fixture IDs and amounts
through the API. It is not evidence of live HubSpot access. The existing seven
unit tests cover provider errors and checkpointing. CI also checks generation
from the pinned official generator source. Use GitHub Actions for observed
results; a configured test is not a passing test until the job completes.

For local fixture verification, set HUBSPOT_MODE=fixture (no HubSpot token),
export the same SERVICE_API_KEY and PORT as .env, start Docker Compose, and
run python smoke.py. Restart the api container and rerun smoke.py to check
persistent job state. This fixture check does not demonstrate a real interrupted live load. The separate [enhanced live verification](test-results/enhanced-live-verification-2026-12-22.md) does: it reconciles source fields against PostgreSQL, abruptly exits the extraction process after a live page commits but before its checkpoint, and verifies replay without duplicates.

Do not use fixture data as proof of live extraction.
