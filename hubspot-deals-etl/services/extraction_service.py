"""Page-at-a-time loads with durable checkpoint-after-load semantics."""
import hashlib
import json
import os
from pathlib import Path
from .data_source import iter_pages, create_data_source


def run_extraction(token, tenant_id, scan_id, state_dir, pipeline, client=None):
    if not tenant_id or not scan_id:
        raise ValueError("Tenant and scan identifiers required")
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{tenant_id}\0{scan_id}".encode()).hexdigest()
    checkpoint = state_dir / (key + ".json")
    state = json.loads(checkpoint.read_text()) if checkpoint.exists() else {"cursor": None, "count": 0, "done": False}
    if state["done"]:
        return state
    for rows, next_cursor in iter_pages(token, tenant_id, scan_id, state["cursor"], client):
        if rows:
            info = pipeline.run(create_data_source(rows))
            info.raise_on_failed_jobs()
        state = {"cursor": next_cursor, "count": state["count"] + len(rows), "done": next_cursor is None}
        temp = checkpoint.with_suffix(".tmp")
        with temp.open("w") as f:
            json.dump(state, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, checkpoint)
    return state
