from django.urls import include, path

urlpatterns = [
    path("", include("pact_service.health.urls")),
]
