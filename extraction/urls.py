from django.urls import path
from extraction import views

urlpatterns = [
    path("scan/start", views.StartView.as_view()),
    path("scan/status/<uuid:job_id>", views.JobStatusView.as_view()),
    path("scan/result/<uuid:job_id>", views.ResultsView.as_view()),
    path("scan/cancel/<uuid:job_id>", views.CancelView.as_view()),
    path("scan/remove/<uuid:job_id>", views.RemoveView.as_view()),
    path("jobs/jobs", views.JobsView.as_view()),
    path("jobs/statistics", views.StatisticsView.as_view()),
    path("health", views.HealthView.as_view()),
]
