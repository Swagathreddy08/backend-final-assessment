# Enhanced live verification — 22 December 2026

[GitHub Actions run #2](https://github.com/Swagathreddy08/backend-final-assessment/actions/runs/51056070771) — success. [Job details](https://github.com/Swagathreddy08/backend-final-assessment/actions/runs/51056070771/job/157640120153).

Tested revision: `68e09223ff9c681926507cd49393a2f89adadee2`.

| Verification | Observed outcome |
| --- | --- |
| Docker build and health | Passed |
| Live HubSpot extraction into DLT/PostgreSQL | 5 unique deals |
| Source-to-destination reconciliation | Passed for identifiers, names, amounts, stage, pipeline, description, requested timestamps and archived status |
| Abrupt exit after the first live page was committed but before checkpoint advancement | Passed |
| Restart extraction in a new process and replay the first page | Passed; every source deal reconciled with no duplicates |
| API restart and persisted scan retrieval | Passed |
| Completed scan idempotency | Passed |

The live job logs explicitly recorded successful source-property matching, interrupted page-load recovery and five unique deals before and after API restart.

The recovery test runs in a separate test-only pipeline and PostgreSQL schema. It checks abrupt extraction-process exit, not termination during an in-flight database transaction or production failover. It uses a small page size against the dedicated read-only HubSpot lab account. No raw records or secrets are published. The service remains the custom FastAPI adapter, with the pinned upstream generator scaffold validated independently in fixture CI.
