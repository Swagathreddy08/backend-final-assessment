from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from datetime import timedelta
from extraction.models import ExtractionJob, IssueRecord

class Command(BaseCommand):
    help = "Seed an existing user's database with clearly synthetic issue history."
    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        user = get_user_model().objects.filter(username=options["username"]).first()
        if not user:
            raise CommandError("Create the user first.")
        with transaction.atomic():
            now = timezone.now()
            job = ExtractionJob.objects.create(owner=user, repository="demo/repopulse-sample",
                                               status="completed", record_count=3,
                                               start_time=now-timedelta(seconds=2), end_time=now)
            for num, title in enumerate(("Review response validation", "Improve page navigation", "Document worker setup"), 1):
                IssueRecord.objects.create(job=job, external_id=num, number=num, title=title,
                    state="open" if num < 3 else "closed", author="sample-user", labels=["demo"],
                    url=f"https://example.invalid/issues/{num}", source_updated_at=now)
        self.stdout.write(self.style.SUCCESS(f"Seeded synthetic job: {job.id}"))
