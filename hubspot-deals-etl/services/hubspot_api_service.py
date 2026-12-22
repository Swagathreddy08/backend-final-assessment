"""HubSpot Deals read-only client; never logs or persists bearer tokens."""
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PROPERTIES = ("dealname", "amount", "dealstage", "pipeline", "closedate",
              "createdate", "hs_lastmodifieddate", "description")


class HubSpotAPIService:
    def __init__(self, opener=urlopen, sleeper=time.sleep, timeout=30):
        self.opener, self.sleep, self.timeout = opener, sleeper, timeout

    def get_data(self, access_token, limit=100, after=None, **kwargs):
        if not access_token or not access_token.strip():
            raise ValueError("Missing HubSpot private app token")
        if not 1 <= int(limit) <= 100:
            raise ValueError("Page size must be 1–100")
        params = {"limit": int(limit), "properties": ",".join(PROPERTIES),
                  "archived": str(bool(kwargs.get("archived", False))).lower()}
        if after is not None:
            params["after"] = str(after)
        url = "https://api.hubapi.com/crm/v3/objects/deals?" + urlencode(params)
        for attempt in range(5):
            req = Request(url, headers={"Authorization": f"Bearer {access_token}",
                                        "Accept": "application/json"})
            try:
                with self.opener(req, timeout=self.timeout) as response:
                    data = json.load(response)
                if not isinstance(data.get("results"), list):
                    raise ValueError("Invalid deals response")
                return data
            except HTTPError as exc:
                if exc.code in (401, 403):
                    raise PermissionError("Invalid token or missing deals read scope") from None
                if exc.code not in (429, 500, 502, 503, 504) or attempt == 4:
                    raise RuntimeError(f"HubSpot HTTP {exc.code}") from None
                try:
                    delay = float(exc.headers.get("Retry-After", 2 ** attempt))
                except (ValueError, TypeError):
                    delay = 2 ** attempt
                self.sleep(min(60, max(0, delay)))
            except (URLError, TimeoutError):
                if attempt == 4:
                    raise RuntimeError("HubSpot connection failed") from None
                self.sleep(2 ** attempt)
        raise RuntimeError("HubSpot retry limit reached")

    def validate_token(self, access_token):
        try:
            self.get_data(access_token, limit=1)
            return True
        except (PermissionError, ValueError):
            return False


APIService = HubSpotAPIService
