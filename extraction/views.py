from django.db import IntegrityError, connection, transaction
from django.db.models import Avg, F, Sum, Count, DurationField, ExpressionWrapper
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, OpenApiParameter
from extraction.models import ExtractionJob
from extraction.serializers import StartSerializer, JobSerializer, IssueSerializer, StatsSerializer, HealthSerializer
from extraction.services import encrypt_token, ProviderError

def owned_job(request, job_id):
    return get_object_or_404(ExtractionJob, owner=request.user, pk=job_id)

class StartView(APIView):
    @extend_schema(request=StartSerializer, responses={202: JobSerializer, 200: JobSerializer})
    def post(self, request):
        serializer = StartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        match = dict(owner=request.user, repository=data["repository"], issue_state=data["issue_state"])
        existing = ExtractionJob.objects.filter(**match, status__in=["pending", "in_progress"]).first()
        if existing:
            return Response(JobSerializer(existing).data, status=200)
        try:
            encrypted = encrypt_token(data["api_token"])
        except ProviderError as exc:
            return Response({"detail": str(exc)}, status=503)
        try:
            with transaction.atomic():
                job = ExtractionJob.objects.create(**match, encrypted_token=encrypted)
        except IntegrityError:
            job = ExtractionJob.objects.filter(**match, status__in=["pending", "in_progress"]).first()
            if not job:
                return Response({"detail": "A concurrent request changed the job state; retry."}, status=409)
            return Response(JobSerializer(job).data, status=200)
        return Response(JobSerializer(job).data, status=202)

class JobStatusView(APIView):
    @extend_schema(responses=JobSerializer)
    def get(self, request, job_id):
        return Response(JobSerializer(owned_job(request, job_id)).data)

class ResultsView(generics.ListAPIView):
    serializer_class = IssueSerializer
    def get_queryset(self):
        self.job = owned_job(self.request, self.kwargs["job_id"])
        return self.job.records.all()
    @extend_schema(responses={200: IssueSerializer(many=True), 409: dict})
    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        if self.job.status != "completed":
            return Response({"detail": "Results are available only for completed jobs."}, status=409)
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

class JobsView(generics.ListAPIView):
    serializer_class = JobSerializer
    @extend_schema(parameters=[OpenApiParameter("status", str, enum=ExtractionJob.Status.values),
                               OpenApiParameter("repository", str)])
    def get(self, request, *args, **kwargs):
        if request.query_params.get("status") and request.query_params["status"] not in ExtractionJob.Status.values:
            return Response({"detail": "Invalid job status."}, status=400)
        return super().get(request, *args, **kwargs)
    def get_queryset(self):
        qs = ExtractionJob.objects.filter(owner=self.request.user)
        for field in ("status", "repository"):
            if self.request.query_params.get(field):
                qs = qs.filter(**{field: self.request.query_params[field]})
        return qs

class StatisticsView(APIView):
    @extend_schema(responses=StatsSerializer)
    def get(self, request):
        qs = ExtractionJob.objects.filter(owner=request.user)
        counts = {key: 0 for key in ExtractionJob.Status.values}
        counts.update({r["status"]: r["n"] for r in qs.values("status").annotate(n=Count("pk"))})
        elapsed = qs.filter(status="completed").aggregate(
            mean=Avg(ExpressionWrapper(F("end_time")-F("start_time"), output_field=DurationField())))["mean"]
        return Response({"total_jobs": sum(counts.values()), "status_counts": counts,
                         "total_records": qs.aggregate(total=Sum("record_count"))["total"] or 0,
                         "average_extraction_seconds": elapsed.total_seconds() if elapsed is not None else None})

class CancelView(APIView):
    @extend_schema(request=None, responses={200: JobSerializer, 409: dict})
    def post(self, request, job_id):
        with transaction.atomic():
            job = get_object_or_404(ExtractionJob.objects.select_for_update(), owner=request.user, pk=job_id)
            if job.status not in ("pending", "in_progress"):
                return Response({"detail": "Cannot cancel a terminal job."}, status=409)
            job.status = "cancelled"
            job.end_time = timezone.now()
            job.encrypted_token = ""
            job.save(update_fields=["status", "end_time", "encrypted_token"])
            return Response(JobSerializer(job).data)

class RemoveView(APIView):
    @extend_schema(responses={204: None, 409: dict})
    def delete(self, request, job_id):
        with transaction.atomic():
            job = get_object_or_404(ExtractionJob.objects.select_for_update(), owner=request.user, pk=job_id)
            if job.status == "in_progress":
                return Response({"detail": "Cancel an active extraction before removal."}, status=409)
            job.delete()
            return Response(status=204)

class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []
    @extend_schema(responses={200: HealthSerializer, 503: HealthSerializer})
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            return Response({"status": "unavailable"}, status=503)
        return Response({"status": "ok"})
