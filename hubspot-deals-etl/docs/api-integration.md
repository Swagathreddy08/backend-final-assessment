# API integration

Read-only HTTPS: GET https://api.hubapi.com/crm/v3/objects/deals.

Authorization: Bearer token from local environment; required private app scope
crm.objects.deals.read. The client requests the named CRM properties, limit
1–100, archived=false by default, and the opaque paging.next.after token.
Timeouts and resource exhaustion (429) and transient 5xx responses use bounded
retry; 401/403 fail without leaking credentials. Response bodies are not logged.

Create the test account and seed five fictional deals manually before a live
test. Example amounts: 5000, 25000, 50000, 75000 and 100000. Include different
pipeline stages, close dates and descriptions. Record actual generated IDs,
not example IDs.
