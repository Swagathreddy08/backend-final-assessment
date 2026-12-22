"""GitHub issues extraction; credentials are encrypted at rest and removed at terminal state."""
import logging
import time
from datetime import timedelta
from cryptography.fernet import Fernet, InvalidToken
import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from extraction.models import ExtractionJob, IssueRecord

logger = logging.getLogger(__name__)

class ProviderError(Exception):
    pass

def cipher():
    if not settings.TOKEN_ENCRYPTION_KEY:
        raise ProviderError("Token encryption is not configured.")
    try:
        return Fernet(settings.TOKEN_ENCRYPTION_KEY.encode())
    except (ValueError, TypeError):
        raise ProviderError("Token encryption is not configured correctly.") from None

def encrypt_token(token):
    return cipher().encrypt(token.encode()).decode()

def fetch_page(repository, issue_state, page, token):
    url = f"https://api.github.com/repos/{repository}/issues"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "RepoPulse-Extraction/1.0"}
    for attempt in range(3):
        try:
            response = requests.get(url, params={"state": issue_state, "per_page": 100, "page": page},
                                    headers=headers, timeout=settings.GITHUB_TIMEOUT, allow_redirects=False)
        except requests.RequestException:
            if attempt == 2:
                raise ProviderError("GitHub network request failed.") from None
            time.sleep(2 ** attempt)
            continue
        if response.status_code in (401, 403) and response.headers.get("X-RateLimit-Remaining") != "0":
            raise ProviderError("GitHub rejected the provided token or repository permissions.")
        if response.status_code == 404:
            raise ProviderError("Repository not found or inaccessible.")
        if response.status_code == 429 or (response.status_code == 403 and response.headers.get("X-RateLimit-Remaining") == "0"):
            if attempt == 2:
                raise ProviderError("GitHub rate limit exceeded. Try later.")
            try:
                delay = min(10, max(1, int(response.headers.get("Retry-After", 2 ** attempt))))
            except ValueError:
                delay = 2 ** attempt
            time.sleep(delay)
            continue
        if response.status_code >= 500 and attempt < 2:
            time.sleep(2 ** attempt)
            continue
        if response.status_code != 200:
            raise ProviderError(f"Unexpected GitHub response ({response.status_code}).")
        try:
            data = response.json()
            if not isinstance(data, list):
                raise ValueError
        except ValueError:
            raise ProviderError("GitHub returned an invalid response.") from None
        return data
    raise ProviderError("GitHub request retries exhausted.")

def parse_issue(item):
    try:
        updated = parse_datetime(item["updated_at"])
        if updated is None or not isinstance(item["title"], str):
            raise ValueError
        return {
            "external_id": int(item["id"]), "number": int(item["number"]),
            "title": item["title"][:500], "state": item["state"],
            "author": (item.get("user") or {}).get("login", "")[:150],
            "labels": [label["name"] for label in item.get("labels", [])],
            "url": item["html_url"], "source_updated_at": updated,
        }
    except (KeyError, TypeError, ValueError, AttributeError):
        raise ProviderError("GitHub returned a malformed issue record.") from None

def claim_next_job():
    with transaction.atomic():
        job = ExtractionJob.objects.select_for_update().filter(status="pending").order_by("created_at").first()
        if not job:
            return None
        job.status = "in_progress"
        job.start_time = timezone.now()
        job.save(update_fields=["status", "start_time"])
        return job.id

def finalize(job_id, *, records=None, error=""):
    with transaction.atomic():
        job = ExtractionJob.objects.select_for_update().filter(pk=job_id, status="in_progress").first()
        if not job:
            return  # cancelled/removed by another request
        if error:
            job.status = "failed"
            job.error = error
        else:
            deduped = {item["external_id"]: item for item in (records or [])}
            IssueRecord.objects.bulk_create([IssueRecord(job=job, **item) for item in deduped.values()], batch_size=500)
            job.status = "completed"
            job.record_count = len(deduped)
        job.encrypted_token = ""
        job.end_time = timezone.now()
        job.save(update_fields=["status", "error", "record_count", "encrypted_token", "end_time"])

def process_job(job_id):
    job = ExtractionJob.objects.filter(pk=job_id, status="in_progress").first()
    if not job:
        return
    try:
        token = cipher().decrypt(job.encrypted_token.encode()).decode()
        records = []
        for page in range(1, settings.GITHUB_MAX_PAGES + 1):
            if not ExtractionJob.objects.filter(pk=job_id, status="in_progress").exists():
                return
            data = fetch_page(job.repository, job.issue_state, page, token)
            if any(not isinstance(row, dict) for row in data):
                raise ProviderError("GitHub returned a malformed issue record.")
            records.extend(parse_issue(row) for row in data if "pull_request" not in row)
            if len(data) < 100:
                break
        else:
            if fetch_page(job.repository, job.issue_state, settings.GITHUB_MAX_PAGES + 1, token):
                raise ProviderError("Extraction reached the page limit; narrow the requested issue state.")
        finalize(job_id, records=records)
        logger.info("Processed job %s", job_id)
    except (ProviderError, InvalidToken) as exc:
        finalize(job_id, error=str(exc) if isinstance(exc, ProviderError) else "Stored token is unreadable.")
    except Exception:
        logger.error("Job %s failed unexpectedly", job_id)
        finalize(job_id, error="Internal extraction failure.")

def recover_stale_jobs(minutes=60):
    cutoff = timezone.now() - timedelta(minutes=minutes)
    return ExtractionJob.objects.filter(status="in_progress", start_time__lt=cutoff).update(
        status="failed", error="Worker interrupted or extraction exceeded the time limit.",
        encrypted_token="", end_time=timezone.now())
