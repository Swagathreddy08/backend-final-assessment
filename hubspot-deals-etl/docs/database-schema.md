# Proposed PostgreSQL schema

Destination dataset: hubspot_crm. DLT normalizes leading underscores into its
destination naming convention; inspect the actual table before applying indexes.

| Field | Logical type |
|---|---|
| id | text |
| dealname, dealstage, pipeline, description | text |
| amount | numeric(20,2) |
| closedate, createdate, lastmodifieddate | timestamp with time zone |
| archived | boolean |
| _tenant_id, _scan_id | text |
| _extracted_at | timestamp with time zone |

Merge business key: tenant and deal ID. Recommended destination indexes after
schema inspection: unique tenant + ID, tenant + dealstage, tenant + closedate.
These index recommendations are not yet applied to a live PostgreSQL database.

Amounts are parsed as Decimal, not floating point. Date strings and epoch
milliseconds become UTC timestamps. Missing values use SQL NULL.
