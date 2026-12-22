from django.conf import settings
from rest_framework import serializers
from extraction.models import ExtractionJob, IssueRecord

class StartSerializer(serializers.Serializer):
    repository = serializers.RegexField(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,98})/[A-Za-z0-9_.-]{1,100}$", max_length=201)
    issue_state = serializers.ChoiceField(choices=ExtractionJob.IssueState.choices, default="all")
    api_token = serializers.CharField(write_only=True, min_length=20, max_length=512, trim_whitespace=True)
    def validate_repository(self, value):
        if value.split("/")[1] in (".", ".."):
            raise serializers.ValidationError("Specify a valid GitHub owner/repository.")
        return value.lower()

class JobSerializer(serializers.ModelSerializer):
    job_id = serializers.UUIDField(source="id", read_only=True)
    class Meta:
        model = ExtractionJob
        fields = ("job_id", "repository", "issue_state", "status", "record_count", "error",
                  "created_at", "start_time", "end_time")
        read_only_fields = fields

class IssueSerializer(serializers.ModelSerializer):
    class Meta:
        model = IssueRecord
        fields = ("external_id", "number", "title", "state", "author", "labels", "url", "source_updated_at")
        read_only_fields = fields

class StatsSerializer(serializers.Serializer):
    total_jobs = serializers.IntegerField()
    status_counts = serializers.DictField(child=serializers.IntegerField())
    total_records = serializers.IntegerField()
    average_extraction_seconds = serializers.FloatField(allow_null=True)

class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()
