# Generator-derived Flask service — observed verification

22 December 2026. Tested revision: `7d0dba8a80dc53450e35ab1b5d412fca864d7d1b`.

- [Fixture run](https://github.com/Swagathreddy08/backend-final-assessment/actions/runs/51057407259) — success.
- [Dedicated live lab run](https://github.com/Swagathreddy08/backend-final-assessment/actions/runs/51057690811) — success.
- [Live job details](https://github.com/Swagathreddy08/backend-final-assessment/actions/runs/51057690811/job/157645711304).

Both runs cloned the pinned official DLT generator, used the assessment configuration, materialized the generated service directory and applied the reviewed Flask-RESTX app, HubSpot services, documentation and hardened Docker definitions before building.

| Check | Observed |
| --- | --- |
| Generation and provenance file | Passed |
| Docker build and health | Passed |
| Swagger 2.0 document and documentation UI | Passed |
| Unauthenticated scan rejected | Passed (401) |
| Fixture: 5 synthetic deals, two pages, correct amounts | Passed |
| Live: 5 unique actual HubSpot lab deal IDs | Passed |
| Live: all requested properties matched PostgreSQL | Passed |
| Live: process interruption after page commit and replay | Passed without duplicates |
| API restart, persistence and idempotency | Passed |
| Ephemeral DB volumes removed | Passed |

The live log explicitly reports successful field reconciliation, abrupt load exit and replay, five unique HubSpot deals, authentication and Swagger. The token was supplied only through the encrypted Actions secret. No raw records or credentials are committed.

This is a customized generator output with the verified single-worker Flask runtime, not an unmodified copy of the upstream Flask application. The generated directory is reproducible on demand rather than vendored into this repository. Only local development/CI Docker execution was tested; stage and production ports are configured, not production deployments. The earlier FastAPI service remains available.
