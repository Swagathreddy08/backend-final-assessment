import unittest
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
from decimal import Decimal
from services.data_source import iter_pages, normalize
from services.extraction_service import run_extraction

class Tests(unittest.TestCase):
    def test_normalization(self):
        row = normalize({"id": 42, "properties": {"amount": "5000.25", "closedate": "2026-12-28T00:00:00Z"}}, "a", "b")
        self.assertEqual(row["amount"], Decimal("5000.25"))
        self.assertEqual(row["id"], "42")
        self.assertEqual(row["_tenant_id"], "a")
        self.assertEqual(row["closedate"].year, 2026)

    def test_pages(self):
        client = Mock()
        client.get_data.side_effect = [{"results": [{"id": 1}], "paging": {"next": {"after": "x"}}}, {"results": [{"id": 2}]}]
        pages = list(iter_pages("secret", "a", "b", client=client))
        self.assertEqual([p[1] for p in pages], ["x", None])
        self.assertEqual(pages[1][0][0]["id"], "2")

    def test_resume_only_after_successful_load(self):
        with TemporaryDirectory() as directory, patch("services.extraction_service.create_data_source", side_effect=lambda rows: rows):
            client = Mock()
            client.get_data.side_effect = [{"results": [{"id": 1}], "paging": {"next": {"after": "x"}}}, {"results": [{"id": 2}]}]
            pipeline = Mock()
            pipeline.run.side_effect = [Mock(), RuntimeError("load failed")]
            with self.assertRaises(RuntimeError):
                run_extraction("token","tenant","scan",directory,pipeline,client)
            client2 = Mock()
            client2.get_data.return_value = {"results": [{"id": 2}]}
            pipeline2 = Mock()
            state = run_extraction("token","tenant","scan",directory,pipeline2,client2)
            client2.get_data.assert_called_once_with("token", after="x")
            self.assertEqual(state["count"], 2)
            self.assertTrue(state["done"])

    def test_repeated_cursor(self):
        client = Mock()
        client.get_data.return_value = {"results": [], "paging": {"next": {"after": "loop"}}}
        with self.assertRaises(RuntimeError):
            list(iter_pages("secret","a","b",client=client))

if __name__ == "__main__":
    unittest.main()
