"""Generator-derived Flask RESTX runtime for the verified HubSpot DLT core."""
import hmac
import os
import json
import threading
import logging
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from flask import Flask, request, jsonify
from flask.json.provider import DefaultJSONProvider
from flask_restx import Api, Resource, fields, abort
from services.extraction_service import run_extraction

class DealJSON(DefaultJSONProvider):
    @staticmethod
    def default(obj):
        if isinstance(obj, (date, datetime)):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return str(obj)
        return DefaultJSONProvider.default(obj)

app = Flask(__name__)
app.json = DealJSON(app)
api = Api(app, title="HubSpot Deals ETL", version="1.0", doc="/docs/",
          authorizations={"Bearer": {"type": "apiKey", "in": "header", "name": "Authorization",
                                     "description": "Enter Bearer followed by the service API key"}})
# RESTX resources use their own JSON encoder; keep timestamps ISO and money exact.
@api.representation("application/json")
def render_json(data, code, headers=None):
    response = app.response_class(app.json.dumps(data), status=code, mimetype="application/json")
    response.headers.extend(headers or {})
    return response

state_dir = Path(os.getenv("STATE_DIR", "/state"))
tenant = os.getenv("TENANT_ID", "test-tenant")
mode = os.getenv("HUBSPOT_MODE", "live")
lock = threading.Lock()
logger = logging.getLogger(__name__)
running = None

def authorized():
    key = os.getenv("SERVICE_API_KEY", "")
    header = request.headers.get("Authorization", "")
    if not key or not hmac.compare_digest(header.encode(), ("Bearer " + key).encode()):
        abort(401, "Invalid service credential")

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
        abort(404, "Unknown scan")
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


scan_body = api.model("Scan", {"scan_id": fields.String(required=True, description="UUID for a resumable scan")})

@app.get("/openapi.json")
def schema():
    # Flask-RESTX emits a Swagger 2.0 document, not OpenAPI 3.
    return jsonify(api.__schema__)

@api.route("/health")
class Health(Resource):
    def get(self):
        try:
            with connect() as conn, conn.cursor() as cur:
                cur.execute("SELECT 1")
        except Exception:
            abort(503, "Database unavailable")
        return {"status": "ok", "mode": mode}

@api.route("/api/v1/scan/start")
class Start(Resource):
    @api.doc(security="Bearer")
    @api.expect(scan_body, validate=True)
    def post(self):
        global running
        authorized()
        try:
            scan_id = UUID(request.get_json()["scan_id"])
        except (KeyError, ValueError, TypeError, AttributeError):
            abort(400, "scan_id must be a UUID")
        if mode not in ("live", "fixture") or (mode == "live" and not os.getenv("HUBSPOT_ACCESS_TOKEN")):
            abort(503, "Configure a HubSpot private-app token")
        with lock:
            if running is not None:
                abort(409, "A scan is already running")
            if job_path(scan_id).exists():
                existing = read_job(scan_id)
                if existing["mode"] != mode:
                    abort(409, "Scan mode differs; use a new scan ID")
                if existing["status"] == "completed":
                    return existing, 202
            data = {"scan_id": str(scan_id), "status": "running", "mode": mode}
            write_job(scan_id, data)
            running = scan_id
            threading.Thread(target=worker, args=(scan_id,), daemon=True).start()
            return data, 202

@api.route("/api/v1/scan/<string:scan_id>/status")
class Status(Resource):
    @api.doc(security="Bearer")
    def get(self, scan_id):
        authorized()
        try:
            scan_id = UUID(scan_id)
        except ValueError:
            abort(400, "scan_id must be a UUID")
        data = read_job(scan_id)
        if data["status"] == "running" and running != scan_id:
            data["status"] = "interrupted"
        return data

@api.route("/api/v1/results/<string:scan_id>/result")
class Results(Resource):
    @api.doc(security="Bearer", params={"limit": "1–1000", "offset": "Nonnegative offset"})
    def get(self, scan_id):
        authorized()
        try:
            scan_id = UUID(scan_id)
        except ValueError:
            abort(400, "scan_id must be a UUID")
        try:
            limit = int(request.args.get("limit", "100"))
            offset = int(request.args.get("offset", "0"))
        except ValueError:
            abort(400, "limit and offset must be integers")
        if not 1 <= limit <= 1000 or offset < 0:
            abort(400, "Invalid pagination")
        data = read_job(scan_id)
        if data["status"] != "completed":
            abort(409, "Scan not completed")
        if data["count"] == 0:
            return {"mode": data["mode"], "count": 0, "results": []}
        from psycopg2 import sql
        from psycopg2.extras import RealDictCursor
        schema_name = "hubspot_" + scan_id.hex
        with connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql.SQL("SELECT * FROM {}.hubspot_deals ORDER BY id LIMIT %s OFFSET %s").format(
                sql.Identifier(schema_name)), (limit, offset))
            rows = cur.fetchall()
        return {"mode": data["mode"], "count": data["count"], "results": [dict(row) for row in rows]}
