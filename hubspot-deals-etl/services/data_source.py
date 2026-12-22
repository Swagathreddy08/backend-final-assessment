"""Normalize CRM data and expose it as a DLT merge resource."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from .hubspot_api_service import HubSpotAPIService


def parse_date(value):
    if value in (None, ""):
        return None
    try:
        if str(value).isdigit():
            return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        raise ValueError("Invalid HubSpot date") from None


def normalize(record, tenant_id, scan_id):
    p = record.get("properties") or {}
    amount = p.get("amount")
    try:
        amount = Decimal(str(amount)) if amount not in (None, "") else None
        if amount is not None and not amount.is_finite():
            raise InvalidOperation
    except InvalidOperation:
        raise ValueError("Invalid deal amount") from None
    return {
        "id": str(record["id"]), "dealname": p.get("dealname"),
        "amount": amount, "dealstage": p.get("dealstage"), "pipeline": p.get("pipeline"),
        "closedate": parse_date(p.get("closedate")),
        "createdate": parse_date(p.get("createdate") or record.get("createdAt")),
        "lastmodifieddate": parse_date(p.get("hs_lastmodifieddate") or record.get("updatedAt")),
        "description": p.get("description"), "archived": bool(record.get("archived", False)),
        "_extracted_at": datetime.now(timezone.utc), "_scan_id": scan_id, "_tenant_id": tenant_id,
    }


def iter_pages(token, tenant_id, scan_id, initial_cursor=None, client=None):
    """Yield each normalized page and the cursor for the next page."""
    client = client or HubSpotAPIService()
    cursor = initial_cursor
    seen = set()
    while True:
        if cursor is not None:
            if cursor in seen:
                raise RuntimeError("Repeated pagination cursor")
            seen.add(cursor)
        response = client.get_data(token, after=cursor)
        rows = [normalize(r, tenant_id, scan_id) for r in response["results"]]
        next_cursor = response.get("paging", {}).get("next", {}).get("after")
        next_cursor = str(next_cursor) if next_cursor is not None else None
        yield rows, next_cursor
        if next_cursor is None:
            break
        cursor = next_cursor


def create_data_source(rows):
    import dlt
    @dlt.resource(name="hubspot_deals", write_disposition="merge",
                  primary_key=["_tenant_id", "id"],
                  columns={"amount": {"data_type": "decimal", "precision": 20, "scale": 2},
                           "_tenant_id": {"data_type": "text", "nullable": False},
                           "_scan_id": {"data_type": "text", "nullable": False}})
    def deals():
        yield from rows
    return deals()
