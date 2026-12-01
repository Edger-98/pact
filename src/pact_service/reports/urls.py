from django.urls import path

from . import views

urlpatterns = [
    path("evidence", views.EvidenceReportView.as_view(), name="evidence-report"),
]
