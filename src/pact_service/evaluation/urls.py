from django.urls import path

from . import views

urlpatterns = [
    path("gate", views.GateView.as_view(), name="gate"),
    path("watch", views.WatchView.as_view(), name="watch"),
    path("redact", views.RedactView.as_view(), name="redact"),
]
