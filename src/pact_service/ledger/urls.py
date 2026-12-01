from django.urls import path

from . import views

urlpatterns = [
    path("decisions", views.DecisionListView.as_view(), name="decision-list"),
    path("decisions/verify", views.VerifyLogView.as_view(), name="decision-verify"),
    path("decisions/<int:seq>", views.DecisionDetailView.as_view(), name="decision-detail"),
]
