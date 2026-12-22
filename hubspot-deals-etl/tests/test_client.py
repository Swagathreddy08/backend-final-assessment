import io
import json
import unittest
from urllib.error import HTTPError
from unittest.mock import Mock
from urllib.parse import urlparse, parse_qs
from services.hubspot_api_service import HubSpotAPIService

class ClientTests(unittest.TestCase):
    def test_auth_and_pagination_parameters(self):
        opener = Mock(return_value=io.BytesIO(json.dumps({"results": []}).encode()))
        client = HubSpotAPIService(opener=opener)
        self.assertEqual(client.get_data("test-token", limit=20, after="a/b")["results"], [])
        req = opener.call_args.args[0]
        self.assertEqual(urlparse(req.full_url).path, "/crm/v3/objects/deals")
        self.assertEqual(parse_qs(urlparse(req.full_url).query)["after"], ["a/b"])
        self.assertEqual(req.get_header("Authorization"), "Bearer test-token")

    def test_rate_limit_retry(self):
        err = HTTPError("https://api.hubapi.com", 429, "Too many", {"Retry-After": "2"}, None)
        sleeper = Mock()
        opener = Mock(side_effect=[err, io.BytesIO(b'{"results": []}')])
        client = HubSpotAPIService(opener=opener, sleeper=sleeper)
        client.get_data("token")
        sleeper.assert_called_once_with(2.0)

    def test_invalid_token(self):
        err = HTTPError("https://api.hubapi.com", 403, "Forbidden", {}, None)
        client = HubSpotAPIService(opener=Mock(side_effect=err))
        self.assertFalse(client.validate_token("token"))
