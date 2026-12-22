# Live HubSpot extraction verification — 22 December 2026

## Observed execution

- [GitHub Actions live verification run #1](https://github.com/Swagathreddy08/backend-final-assessment/actions/runs/51006353152) — **success**.
- [Live verification job](https://github.com/Swagathreddy08/backend-final-assessment/actions/runs/51006353152/job/157471440668)
- Tested revision: `cc33e12081cbaebc99c59c0aff478548a034a8a8`.
- Live workflow dispatched manually with an expected count of five deals; the dedicated HubSpot lab used a read-only private app. Credentials were supplied by an encrypted Actions secret, never committed to the repository.

## Verified checks

| Check | Observed result |
| --- | --- |
| Docker Compose build and service health | Passed |
| HubSpot live extraction and DLT load into PostgreSQL | Passed |
| Five distinct numeric HubSpot deal IDs returned through the authenticated API | Passed |
| Required deal names/stages and valid nonnegative amounts | Passed |
| Completed scan idempotency | Passed |
| Restart API and retrieve persisted results | Passed |
| Shutdown and remove temporary CI test volumes | Passed |

The job logged the following message both before and after the API restart:

```
PASS: live extraction, 5 unique HubSpot deals loaded to PostgreSQL; completed scan idempotent.
```

## Scope and limitations

The live run used the five existing lab deals, not the synthetic records in the fixture suite. It verifies the record count, unique numeric IDs, required fields, nonnegative amounts and persistent results; it does not independently assert exact field-by-field equality against manually recorded source values or demonstrate a live interrupted-load recovery. The fixture workflow separately checks pagination and fixture amounts, and the existing unit tests cover error handling and checkpointing. The raw CRM records and token are deliberately omitted from this public report.

The service is the repository's FastAPI adapter, not a claim that the entire service was produced by the official generator.
