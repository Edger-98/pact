from django.urls import include, path

urlpatterns = [
    path("", include("pact_service.health.urls")),
    path("v1/", include("pact_service.ledger.urls")),
    path("v1/", include("pact_service.evaluation.urls")),
    path("v1/", include("pact_service.policies.urls")),
    path("v1/reports/", include("pact_service.reports.urls")),
]
