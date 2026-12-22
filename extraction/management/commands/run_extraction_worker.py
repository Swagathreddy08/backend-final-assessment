import time
from django.core.management.base import BaseCommand
from extraction.services import claim_next_job, process_job, recover_stale_jobs

class Command(BaseCommand):
    help = "Process queued extraction jobs using a dedicated worker process."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--poll", type=float, default=2)

    def handle(self, *args, **options):
        if options["poll"] <= 0:
            self.stderr.write("Poll interval must be positive.")
            return
        while True:
            recover_stale_jobs()
            job_id = claim_next_job()
            if job_id:
                process_job(job_id)
            elif options["once"]:
                return
            else:
                time.sleep(options["poll"])
            if options["once"]:
                return
