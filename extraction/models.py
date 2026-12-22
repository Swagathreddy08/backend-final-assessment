import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q

class ExtractionJob(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
    class IssueState(models.TextChoices):
        OPEN = "open"
        CLOSED = "closed"
        ALL = "all"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="extractions")
    repository = models.CharField(max_length=201)
    issue_state = models.CharField(max_length=10, choices=IssueState.choices, default=IssueState.ALL)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    encrypted_token = models.TextField(blank=True)
    record_count = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    start_time = models.DateTimeField(null=True, blank=True)
    end_time = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ["-created_at", "id"]
        indexes = [models.Index(fields=["owner", "status", "-created_at"])]
        constraints = [
            models.UniqueConstraint(fields=["owner", "repository", "issue_state"],
                condition=Q(status__in=["pending", "in_progress"]), name="one_active_repo_state")
        ]

class IssueRecord(models.Model):
    job = models.ForeignKey(ExtractionJob, on_delete=models.CASCADE, related_name="records")
    external_id = models.PositiveBigIntegerField()
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=500)
    state = models.CharField(max_length=16)
    author = models.CharField(max_length=150, blank=True)
    labels = models.JSONField(default=list)
    url = models.URLField(max_length=500)
    source_updated_at = models.DateTimeField()
    class Meta:
        ordering = ["number", "id"]
        constraints = [models.UniqueConstraint(fields=["job", "external_id"], name="unique_job_external_issue")]
