"""Live lab-only reconciliation and crash/replay test. Never prints CRM records."""
import os
import subprocess
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from psycopg2 import sql
from psycopg2.extras import RealDictCursor
import dlt

from app import connect
from services.extraction_service import run_extraction
from services.hubspot_api_service import HubSpotAPIService
from smoke_client import request

SCAN = "e19814ea-e721-42e7-b76c-38fce03d586f"
RECOVERY = "ee4e1968-f285-4c84-826a-ef711342974b"
TOKEN = os.environ["HUBSPOT_ACCESS_TOKEN"]
TENANT = os.getenv("TENANT_ID", "test-tenant")
FOLDER = Path("/state/recovery-verification")
SCHEMA = "hubspot_recovery_" + UUID(RECOVERY).hex
COUNT = int(os.getenv("EXPECTED_DEALS", "5"))

class SmallPageClient(HubSpotAPIService):
    def get_data(self, token, after=None):
        return super().get_data(token, limit=2, after=after)

def raw_snapshot():
    source = {}
    cursor = None
    seen = set()
    client = SmallPageClient()
    while True:
        page = client.get_data(TOKEN, after=cursor)
        for row in page["results"]:
            key = str(row["id"])
            assert key not in source, "Duplicate source deal"
            source[key] = row
        cursor = page.get("paging", {}).get("next", {}).get("after")
        if cursor is None:
            return source
        assert cursor not in seen, "Repeated source cursor"
        seen.add(cursor)

def date(value):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        result = value
    elif str(value).isdigit():
        result = datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)
    else:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)

def amount(value):
    return None if value in (None, "") else Decimal(str(value))

def reconcile(source, rows):
    assert len(rows) == COUNT == len(source), "Source/destination count mismatch"
    index = {str(row["id"]): row for row in rows}
    assert len(index) == len(rows) and index.keys() == source.keys(), "Source/destination IDs differ"
    for key, original in source.items():
        props = original.get("properties") or {}
        row = index[key]
        for field in ("dealname", "dealstage", "pipeline", "description"):
            assert row.get(field) == props.get(field), f"Field mismatch: {field}"
        assert amount(row.get("amount")) == amount(props.get("amount")), "Amount mismatch"
        for field, value in (
            ("closedate", props.get("closedate")),
            ("createdate", props.get("createdate") or original.get("createdAt")),
            ("lastmodifieddate", props.get("hs_lastmodifieddate") or original.get("updatedAt")),
        ):
            assert date(row.get(field)) == date(value), f"Timestamp mismatch: {field}"
        assert bool(row.get("archived")) == bool(original.get("archived", False)), "Archive flag mismatch"

def load_recovery(crash):
    pipeline = dlt.pipeline(pipeline_name=SCHEMA, destination="postgres",
                            dataset_name=SCHEMA, pipelines_dir=str(FOLDER / "pipelines"))

    class ExitAfterFirstCommit:
        def run(self, resource):
            info = pipeline.run(resource)
            info.raise_on_failed_jobs()
            os._exit(83)  # after database commit, before checkpoint write

    result = run_extraction(TOKEN, TENANT, RECOVERY, FOLDER / "checkpoints",
                            ExitAfterFirstCommit() if crash else pipeline,
                            client=SmallPageClient())
    assert result["done"] and result["count"] == COUNT, "Recovery checkpoint incorrect"

def recovery_rows():
    with connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql.SQL("SELECT * FROM {}.hubspot_deals ORDER BY id").format(sql.Identifier(SCHEMA)))
        return cur.fetchall()

def main():
    assert os.environ.get("HUBSPOT_MODE") == "live", "Live lab account required"
    source = raw_snapshot()
    assert len(source) == COUNT and COUNT > 2, "Unexpected lab size"
    reconcile(source, request(f"/api/v1/results/{SCAN}/result")["results"])
    print("PASS: all requested source deal properties match the API's PostgreSQL rows.")
    child = subprocess.run([sys.executable, __file__, "--crash"], check=False)
    assert child.returncode == 83, "Expected abrupt exit did not occur"
    assert len(recovery_rows()) == 2, "First page was not committed before interruption"
    assert not list((FOLDER / "checkpoints").glob("*.json")), "Checkpoint unexpectedly advanced"
    child = subprocess.run([sys.executable, __file__, "--resume"], check=False)
    assert child.returncode == 0, "Resume process failed"
    reconcile(raw_snapshot(), recovery_rows())
    print("PASS: abrupt process exit after live page commit; resumed and reconciled every deal without duplicates.")

if __name__ == "__main__":
    if sys.argv[1:] == ["--crash"]:
        load_recovery(True)
    elif sys.argv[1:] == ["--resume"]:
        load_recovery(False)
    else:
        main()
