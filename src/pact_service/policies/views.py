from django.db import IntegrityError
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pact.policy import PolicyError

from .models import PolicyVersion
from .serializers import PolicyUploadSerializer, PolicyVersionSerializer
from .services import activate_version, deactivate_policy, save_policy


class PolicyListView(generics.ListAPIView):
    """GET lists every stored version; POST validates and stores a new one."""

    required_scope = "admin"
    serializer_class = PolicyVersionSerializer

    def get_queryset(self):
        queryset = PolicyVersion.objects.all()
        if self.request.query_params.get("active") in ("1", "true"):
            queryset = queryset.filter(is_active=True)
        return queryset

    def post(self, request: Request) -> Response:
        upload = PolicyUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        try:
            version = save_policy(
                upload.validated_data["source"], activate=upload.validated_data["activate"]
            )
        except PolicyError as exc:
            return Response({"source": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except IntegrityError:
            return Response(
                {"source": ["This policy version already exists. Bump the version to change it."]},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(PolicyVersionSerializer(version).data, status=status.HTTP_201_CREATED)


class PolicyVersionDetailView(generics.RetrieveAPIView):
    required_scope = "admin"
    serializer_class = PolicyVersionSerializer

    def get_object(self):
        return get_object_or_404(
            PolicyVersion, policy_id=self.kwargs["policy_id"], version=self.kwargs["version"]
        )


class ActivateVersionView(APIView):
    required_scope = "admin"

    def post(self, request: Request, policy_id: str, version: str) -> Response:
        stored = get_object_or_404(PolicyVersion, policy_id=policy_id, version=version)
        return Response(PolicyVersionSerializer(activate_version(stored)).data)


class DeactivatePolicyView(APIView):
    required_scope = "admin"

    def post(self, request: Request, policy_id: str) -> Response:
        return Response({"policy_id": policy_id, "deactivated": deactivate_policy(policy_id)})
