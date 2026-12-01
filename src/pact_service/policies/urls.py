from django.urls import path

from . import views

urlpatterns = [
    path("policies", views.PolicyListView.as_view(), name="policy-list"),
    path(
        "policies/<str:policy_id>/deactivate",
        views.DeactivatePolicyView.as_view(),
        name="policy-deactivate",
    ),
    path(
        "policies/<str:policy_id>/<str:version>",
        views.PolicyVersionDetailView.as_view(),
        name="policy-version",
    ),
    path(
        "policies/<str:policy_id>/<str:version>/activate",
        views.ActivateVersionView.as_view(),
        name="policy-activate",
    ),
]
