"""DRF authentication and permissions based on PACT API keys."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from rest_framework import authentication, exceptions, permissions

from .models import KEY_PREFIX, ApiKey


class ApiKeyAuthentication(authentication.BaseAuthentication):
    """Reads ``Authorization: Bearer pact_<prefix>_<secret>``."""

    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode("latin-1")
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0] != self.keyword:
            raise exceptions.AuthenticationFailed("Use 'Authorization: Bearer <PACT API key>'.")
        raw_key = parts[1]
        if not raw_key.startswith(KEY_PREFIX) or raw_key.count("_") < 2:
            raise exceptions.AuthenticationFailed("Malformed API key.")
        prefix = raw_key[len(KEY_PREFIX) :].split("_", 1)[0]
        key = ApiKey.objects.filter(prefix=prefix, is_active=True).first()
        if key is None or not key.matches(raw_key):
            raise exceptions.AuthenticationFailed("Invalid or revoked API key.")
        now = timezone.now()
        if key.last_used_at is None or now - key.last_used_at > timedelta(minutes=1):
            ApiKey.objects.filter(pk=key.pk).update(last_used_at=now)
        return (None, key)

    def authenticate_header(self, request):
        return self.keyword


class HasScope(permissions.BasePermission):
    """Allows the request when the API key has the view's ``required_scope``.

    A view without a ``required_scope`` is denied, so a new endpoint is
    closed until someone decides who may call it.
    """

    message = "This API key does not have the scope this endpoint needs."

    def has_permission(self, request, view) -> bool:
        scope = getattr(view, "required_scope", None)
        if scope is None:
            return False
        key = request.auth
        if not isinstance(key, ApiKey):
            raise exceptions.NotAuthenticated()
        return key.has_scope(scope)
