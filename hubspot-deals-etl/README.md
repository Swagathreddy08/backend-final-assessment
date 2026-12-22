# HubSpot Deals ETL — assessment integration draft

This is an original, isolated implementation of the HubSpot Deals extraction
requirement. The root Django project remains unchanged. The assessment-provided
generator uses Flask; generator-config.json records the requested template name,
service and ports. This folder is the independently testable integration code,
not a claim that the generated Flask service has been fully wired or deployed.

## Run locally

1. Install Python 3.11+, PostgreSQL and the dependencies:
   `python -m pip install -r requirements.txt`.
2. In a HubSpot test account, create five fictional deals and a private app with
   `crm.objects.deals.read`. Store its token only in your local environment as
   `HUBSPOT_ACCESS_TOKEN`; never commit it or include it in screenshots.
3. Set DLT PostgreSQL destination credentials via its environment variables:
   `DESTINATION__POSTGRES__CREDENTIALS__HOST`, `PORT`, `DATABASE`,
   `USERNAME`, `PASSWORD` (each with the same full prefix).
4. Run `python run.py --tenant test-tenant --scan test-001`.
   Repeating a scan ID resumes from the last successfully loaded page; a new
   scan ID starts a fresh read.
5. Query the destination table and verify the five test records.

The cursor and record count are stored locally after a successful load; restarting
a scan may replay its last page following a crash, but DLT merges by tenant and
deal ID. Run only one worker per tenant/scan pair. Avoid concurrent jobs on
the same DLT pipeline.

## Verification

`python -m unittest discover -s tests -v`

Seven fixture-based unit tests passed, covering normalization, pagination,
repeated-cursor rejection, authentication, rate limiting and resume following a failed load. They do not establish
live HubSpot or PostgreSQL connectivity. Live verification, generated web API
wiring, Docker launch checks and screenshot evidence remain outstanding.
