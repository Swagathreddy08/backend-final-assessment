# RepoPulse — GitHub Issue Extraction API

A Django REST API that collects issue metadata from a GitHub repository into a persistent, queryable snapshot. Teams can use it to track work without repeatedly downloading issue history. Pull requests are excluded from the issue dataset.

## Architecture

```mermaid
flowchart LR
    A[Authenticated client] --> B[Django REST API]
    B --> C[(PostgreSQL or SQLite)]
    D[Dedicated extraction worker] --> C
    D --> E[GitHub REST API]
    E --> D
    D --> C
```

The API queues an extraction and returns a UUID immediately. A worker claims it, requests bounded pages from GitHub, validates records and atomically commits the extracted issues. Clients poll the status, cancel an unfinished job, inspect results and query aggregate statistics.

- Django 5.2, Django REST Framework, Python 3.12
- PostgreSQL for concurrent deployments; SQLite for single-worker development
- DRF token authentication and per-user isolation
- Duplicate active job prevention and unique issue records
- Bounded pagination, retry handling and transactional state changes
- Fernet-encrypted source credentials; ciphertext erased at terminal state
- Swagger UI, versioned API, migrations, CI and deterministic tests

## Local setup

Create a virtual environment and activate it:

```sh
python -m venv .venv
# POSIX
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Copy .env.example to .env and generate secrets:

```sh
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set DJANGO_SECRET_KEY and TOKEN_ENCRYPTION_KEY using the generated values. Do not commit .env. SQLite is the default. To use PostgreSQL, uncomment and configure POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST and POSTGRES_PORT in .env (choose a password), then optionally run docker compose up -d postgres before migration. Use PostgreSQL for multiple workers.

```sh
python manage.py migrate
python manage.py createsuperuser
python manage.py drf_create_token YOUR_USERNAME
python manage.py runserver
```

In a second terminal activate the same environment and start the worker:

```sh
python manage.py run_extraction_worker
```

Use --once to process a single pending job. An interrupted in-progress job older than 60 minutes is marked failed when the worker polls again.

Open [Swagger UI](http://localhost:8000/api/v1/docs/) or [Django admin](http://localhost:8000/admin/). Click Authorize in Swagger and enter the local generated token. API requests use the header Authorization: Token YOUR_API_TOKEN.

## API reference

All endpoints are relative to http://localhost:8000/api/v1. All except health require an API token. The GitHub source token is separate from the local DRF token; use a fine-grained GitHub token with read access to issues for the intended repository.

| Method | Resource | Behavior |
|---|---|---|
| POST | /scan/start | 202 accepted; 200 existing active job on duplicate |
| GET | /scan/status/{job_id} | 200 job details; 404 unknown or foreign ID |
| GET | /scan/result/{job_id} | 200 paginated issues; 409 until complete |
| POST | /scan/cancel/{job_id} | 200 cancelled; 409 terminal job |
| DELETE | /scan/remove/{job_id} | 204 delete job and records; 409 if in progress |
| GET | /jobs/jobs | 200 paginated list; optional status/repository filters |
| GET | /jobs/statistics | 200 status breakdown, total records, mean completed duration |
| GET | /health | 200 healthy or 503 database unavailable |

Pagination accepts limit and offset; default 25, maximum 100 records per page.

Example request to POST /scan/start (placeholder source credential, not a working token):

```json
{
  "repository": "org/repository",
  "issue_state": "all",
  "api_token": "REPLACE_WITH_YOUR_GITHUB_TOKEN"
}
```

Issue-state filters: all, open, closed. Poll /scan/status/{job_id} every few seconds until completed, failed, or cancelled. On completion, request /scan/result/{job_id}?limit=25&offset=0. See the OpenAPI schema for detailed response types.

## Testing and a safe demo

Seed a synthetic completed snapshot without calling GitHub:

```sh
python manage.py seed_demo YOUR_USERNAME
python manage.py test
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --file schema.yaml --validate
```

The deterministic test suite covers happy paths, ownership, malformed requests, duplicate jobs, cancellation, provider failure, interruption recovery, retry, pagination, statistics and deletion. CI is configured with PostgreSQL.

For a live integration test, use a dedicated GitHub repository and least-privilege source token. Queue a job, poll until completion, compare a few issue numbers and titles against GitHub, then delete the job. No live credentials or source data are bundled.

## Operational notes

- Database transactions protect job transitions; cancelling a job prevents it from being marked completed later. PostgreSQL is recommended for concurrent worker operation.
- Each snapshot is bounded (default 20 pages; configurable). If more records exist, the job fails clearly rather than silently truncating. The provider uses a fixed GitHub API origin, disables redirects and retries transient errors with bounded delays.
- Keep the credential encryption key stable while jobs are queued. Store it separately from database backups and protect source tokens according to organizational policy.
- Use HTTPS, strong secrets, restricted hosts, a production WSGI server, persistent PostgreSQL and monitored worker processes for deployment.
- SQLite was used for local automated tests; PostgreSQL CI and live GitHub extraction must be verified in the target environment.

## Assessment alignment

Original reference implementation against the retrieved extraction-service testing guidelines, including seeded workflow, real extraction workflow support, and negative cases. The separate practical assignment document was inaccessible; confirm its domain-specific requirements before representing this project as the completed official assignment.

Reference: [API testing guidelines](https://github.com/greentreegroup/policy/blob/main/TEST-GUIDELINES-V1.md).
