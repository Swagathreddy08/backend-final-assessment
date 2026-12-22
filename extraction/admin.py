from django.contrib import admin
from extraction.models import ExtractionJob, IssueRecord

@admin.register(ExtractionJob)
class JobAdmin(admin.ModelAdmin):
    list_display = ("id", "owner", "repository", "status", "record_count", "created_at")
    list_filter = ("status", "issue_state")
    search_fields = ("repository", "owner__username")
    exclude = ("encrypted_token",)
    readonly_fields = ("id", "owner", "repository", "issue_state", "status", "record_count", "error",
                       "created_at", "start_time", "end_time")
    def has_add_permission(self, request):
        return False

@admin.register(IssueRecord)
class IssueAdmin(admin.ModelAdmin):
    list_display = ("job", "number", "title", "state", "author")
    search_fields = ("title", "author")
