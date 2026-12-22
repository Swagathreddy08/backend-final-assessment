"""Single-worker, single-tenant HubSpot DLT API. Configure credentials via environment."""
import hmac
import os
import json
import threading
import logging
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from services.extraction_service import run_extraction

app = FastAPI(title="HubSpot Deals ETL", version="1.0", docs_url="/docs/")
security = HTTPBearer(auto_error=False)
state_dir = Path(os.getenv("STATE_DIR", "/state")) 
tenant = os.getenv("TENANT_ID", "test-tenant")
mode = os.getenv("HUBSPOT_MODE", "live")
lock = threading.Lock()
logger = logging.getLogger(__name__)
running = None

def authorized(credentials: HTTPAuthorizationCredentials = Depends(security)):
    key = os.getenv("SERVICE_API_KEY", "")
    if not key or not credentials or not hmac.compare_digest(credentials.credentials, key):
        raise HTTPException(401, "Invalid service credential", headers={"WWW-Authenticate": "Bearer"})

def connect():
    import psycopg2
    prefix = "DESTINATION__POSTGRES__CREDENTIALS__"
    return psycopg2.connect(host=os.environ[prefix+"HOST"], port=os.getenv(prefix+"PORT","5432"),
        dbname=os.environ[prefix+"DATABASE"], user=os.environ[prefix+"USERNAME"],
        password=os.environ[prefix+"PASSWORD"], connect_timeout=5)

def job_path(scan_id: UUID):
    return state_dir / "jobs" / (str(scan_id)+".json")

def read_job(scan_id):
    path = job_path(scan_id)
    if not path.exists():
        raise HTTPException(404, "Unknown scan")
    return json.loads(path.read_text())

def write_job(scan_id, data):
    path = job_path(scan_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    os.replace(tmp, path)

class FixtureClient:
    """Synthetic test data; never contacts HubSpot."""
    def get_data(self, token, after=None):
        records = []
        for i, amount in enumerate([5000,25000,50000,75000,100000], 1):
            records.append({"id": f"fixture-{i}", "properties": {
                "dealname": f"Synthetic pilot {i}", "amount": str(amount),
                "dealstage": ["qualified","presentation","closedwon","closedlost","qualified"][i-1],
                "pipeline": "test", "closedate": f"2027-01-0{i}T00:00:00Z",
                "description": "Synthetic CI fixture, not HubSpot CRM data"}})
        if after is None:
            return {"results": records[:2], "paging":{"next":{"after":"page2"}}}
        if after == "page2":
            return {"results": records[2:]}
        raise ValueError("Unknown fixture cursor")

def worker(scan_id):
    global running
    try:
        import dlt
        # Per-scan snapshot avoids overwriting earlier scans and isolates pipeline state.
        name = "hubspot_" + scan_id.hex
        pipeline = dlt.pipeline(pipeline_name=name, destination="postgres",
            dataset_name=name, pipelines_dir=str(state_dir / "pipelines"))
        result = run_extraction(os.getenv("HUBSPOT_ACCESS_TOKEN","") if mode == "live" else "fixture-only",
             tenant, str(scan_id), state_dir / "checkpoints", pipeline,
             client=FixtureClient() if mode == "fixture" else None)
        write_job(scan_id, {"scan_id":str(scan_id),"status":"completed","mode":mode,"count":result["count"]})
    except Exception:
        # Never log provider exception strings, which may include credentials or CRM data.
        logger.error("Scan %s failed", scan_id)
        write_job(scan_id, {"scan_id":str(scan_id),"status":"failed","mode":mode})
    finally:
        with lock:
            running = None

class Scan(BaseModel):
    scan_id: UUID

@app.get("/health")
def health():
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
    except Exception:
        raise HTTPException(503, "Database unavailable")
    return {"status":"ok","mode":mode}

@app.post("/api/v1/scan/start", status_code=202, dependencies=[Depends(authorized)])
def start(scan: Scan):
    global running
    if mode not in ("live","fixture") or (mode == "live" and not os.getenv("HUBSPOT_ACCESS_TOKEN")):
        raise HTTPException(503, "Configure a HubSpot private-app token")
    with lock:
        if running is not None:
            raise HTTPException(409, "A scan is already running")
        if job_path(scan.scan_id).exists():
            existing = read_job(scan.scan_id)
            if existing["mode"] != mode:
                raise HTTPException(409, "Scan mode differs; use a new scan ID")
            if existing["status"] == "completed":
                return existing
        data = {"scan_id":str(scan.scan_id),"status":"running","mode":mode}
        write_job(scan.scan_id,data)
        running = scan.scan_id
        threading.Thread(target=worker,args=(scan.scan_id,),daemon=True).start()
        return data

@app.get("/api/v1/scan/{scan_id}/status", dependencies=[Depends(authorized)])
def status(scan_id: UUID):
    data = read_job(scan_id)
    if data["status"] == "running" and running != scan_id:
        data["status"] = "interrupted"
    return data

@app.get("/api/v1/results/{scan_id}/result", dependencies=[Depends(authorized)])
def results(scan_id: UUID, limit: int = Query(100,ge=1,le=1000), offset: int = Query(0,ge=0)):
    data = read_job(scan_id)
    if data["status"] != "completed":
        raise HTTPException(409,"Scan not completed")
    if data["count"] == 0:
        return {"mode":data["mode"],"count":0,"results":[]}
    from psycopg2 import sql
    from psycopg2.extras import RealDictCursor
    schema = "hubspot_" + scan_id.hex
    with connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql.SQL("SELECT * FROM {}.hubspot_deals ORDER BY id LIMIT %s OFFSET %s").format(sql.Identifier(schema)),(limit,offset))
        rows = cur.fetchall()
    return {"mode":data["mode"],"count":data["count"],"results":[dict(row) for row in rows]}
