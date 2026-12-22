from unittest.mock import patch
from datetime import timedelta
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework.authtoken.models import Token
from extraction.models import ExtractionJob, IssueRecord
from extraction.services import claim_next_job, process_job, finalize, recover_stale_jobs, ProviderError, fetch_page
from unittest.mock import Mock

@override_settings(TOKEN_ENCRYPTION_KEY=Fernet.generate_key().decode())
class ExtractionTests(APITestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="reviewer")
        self.other = get_user_model().objects.create_user(username="someone-else")
        self.client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.create(user=self.owner).key)
        self.body = {"repository": "Example/Project", "issue_state": "all", "api_token": "test-token-" + "x"*30}

    def start(self):
        res = self.client.post("/api/v1/scan/start", self.body, format="json")
        self.assertEqual(res.status_code, 202)
        return res.data["job_id"]

    def seed(self, status="completed", owner=None, records=0, repo="demo/example"):
        now = timezone.now()
        job = ExtractionJob.objects.create(owner=owner or self.owner, repository=repo,
             status=status, record_count=records, start_time=now-timedelta(seconds=3), end_time=now)
        for n in range(records):
            IssueRecord.objects.create(job=job, external_id=n+1, number=n+1,
                title=f"Issue {n+1}", state="open", author="demo", url=f"https://github.com/demo/example/issues/{n+1}",
                source_updated_at=now)
        return job

    def test_health_and_authentication(self):
        self.client.credentials()
        self.assertEqual(self.client.get("/api/v1/health").data, {"status": "ok"})
        self.assertEqual(self.client.get("/api/v1/jobs/jobs").status_code, 401)

    def test_start_and_duplicate(self):
        job_id = self.start()
        job = ExtractionJob.objects.get(pk=job_id)
        self.assertEqual(job.repository, "example/project")
        self.assertNotIn(self.body["api_token"], job.encrypted_token)
        response = self.client.post("/api/v1/scan/start", self.body, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["job_id"], job_id)
        self.assertNotIn("encrypted_token", response.data)
        self.assertEqual(ExtractionJob.objects.count(), 1)

    def test_malformed_start(self):
        for body in ({}, {"repository":"../../etc/passwd", "api_token":"a"*40},
                     {"repository":"foo/bar", "api_token":"too-short"},
                     {"repository":"foo/bar", "api_token":"a"*40, "issue_state":"bad"}):
            with self.subTest(body=body):
                self.assertEqual(self.client.post("/api/v1/scan/start", body, format="json").status_code, 400)

    def test_missing_job_and_cross_owner_isolation(self):
        import uuid
        foreign = self.seed(owner=self.other)
        for job_id in (foreign.id, uuid.uuid4()):
            for action in ("status", "result"):
                self.assertEqual(self.client.get(f"/api/v1/scan/{action}/{job_id}").status_code, 404)
            self.assertEqual(self.client.post(f"/api/v1/scan/cancel/{job_id}").status_code, 404)
            self.assertEqual(self.client.delete(f"/api/v1/scan/remove/{job_id}").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/scan/status/not-a-uuid").status_code, 404)

    def test_pending_results_and_cancellation(self):
        job_id = self.start()
        self.assertEqual(self.client.get(f"/api/v1/scan/result/{job_id}").status_code, 409)
        res = self.client.post(f"/api/v1/scan/cancel/{job_id}")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "cancelled")
        self.assertEqual(ExtractionJob.objects.get(pk=job_id).encrypted_token, "")
        self.assertEqual(self.client.post(f"/api/v1/scan/cancel/{job_id}").status_code, 409)

    def test_pagination_and_deletion(self):
        job = self.seed(records=28)
        res = self.client.get(f"/api/v1/scan/result/{job.id}?limit=10&offset=20")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["count"], 28)
        self.assertEqual(len(res.data["results"]), 8)
        self.assertEqual(res.data["results"][0]["number"], 21)
        self.assertEqual(self.client.post(f"/api/v1/scan/cancel/{job.id}").status_code, 409)
        self.assertEqual(self.client.delete(f"/api/v1/scan/remove/{job.id}").status_code, 204)
        self.assertEqual(IssueRecord.objects.count(), 0)
        self.assertEqual(self.client.get(f"/api/v1/scan/status/{job.id}").status_code, 404)

    def test_stats_and_filter(self):
        self.seed(records=3)
        self.seed(status="failed", repo="demo/failure")
        self.seed(owner=self.other, records=4)
        data = self.client.get("/api/v1/jobs/statistics").data
        self.assertEqual(data["total_jobs"], 2)
        self.assertEqual(data["total_records"], 3)
        self.assertEqual(data["status_counts"]["completed"], 1)
        self.assertAlmostEqual(data["average_extraction_seconds"], 3)
        filtered = self.client.get("/api/v1/jobs/jobs?status=failed")
        self.assertEqual(filtered.data["count"], 1)
        self.assertEqual(self.client.get("/api/v1/jobs/jobs?status=unknown").status_code, 400)

    @patch("extraction.services.fetch_page")
    def test_worker_success(self, fetch):
        job_id = self.start()
        fetch.return_value = [
            {"id": 1, "number": 7, "title": "Fix dashboard", "state": "open",
             "user": {"login":"octo"}, "labels":[{"name":"bug"}], "html_url":"https://github.com/example/project/issues/7",
             "updated_at":"2025-01-02T03:04:05Z"},
            {"pull_request": {}, "id": 2},
        ]
        self.assertEqual(str(claim_next_job()), job_id)
        process_job(job_id)
        job = ExtractionJob.objects.get(pk=job_id)
        self.assertEqual(job.status, "completed")
        self.assertEqual(job.record_count, 1)
        self.assertEqual(job.records.get().labels, ["bug"])
        self.assertEqual(job.encrypted_token, "")
        self.assertEqual(self.client.get(f"/api/v1/scan/result/{job_id}").data["count"], 1)

    @patch("extraction.services.fetch_page", side_effect=ProviderError("GitHub unavailable."))
    def test_worker_failure(self, fetch):
        job_id = self.start()
        claim_next_job()
        process_job(job_id)
        job = ExtractionJob.objects.get(pk=job_id)
        self.assertEqual(job.status, "failed")
        self.assertEqual(job.error, "GitHub unavailable.")
        self.assertEqual(job.encrypted_token, "")

    def test_worker_cannot_overwrite_cancellation(self):
        job_id = self.start()
        claim_next_job()
        self.assertEqual(self.client.delete(f"/api/v1/scan/remove/{job_id}").status_code, 409)
        self.client.post(f"/api/v1/scan/cancel/{job_id}")
        finalize(job_id, records=[])
        self.assertEqual(ExtractionJob.objects.get(pk=job_id).status, "cancelled")

    def test_stale_worker_recovery(self):
        job_id = self.start()
        claim_next_job()
        ExtractionJob.objects.filter(pk=job_id).update(start_time=timezone.now()-timedelta(hours=2))
        self.assertEqual(recover_stale_jobs(), 1)
        self.assertEqual(ExtractionJob.objects.get(pk=job_id).status, "failed")

    @patch("extraction.services.time.sleep")
    @patch("extraction.services.requests.get")
    def test_provider_rate_limit_retry(self, get, sleep):
        limited = Mock(status_code=429, headers={"Retry-After":"1"})
        ok = Mock(status_code=200, headers={}, **{"json.return_value":[]})
        get.side_effect = [limited, ok]
        self.assertEqual(fetch_page("demo/example", "all", 1, "secret"), [])
        sleep.assert_called_once_with(1)
        self.assertEqual(get.call_count, 2)
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
