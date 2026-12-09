import hashlib
import ipaddress
import secrets

from django.db import transaction
from django.utils import timezone

from Backend.models import LoginHistory, UserSession


LOGIN_HISTORY_LIMIT = 100


def _request_metadata(request):
    ip_address = request.META.get('REMOTE_ADDR') or None
    try:
        if ip_address:
            ipaddress.ip_address(ip_address)
    except ValueError:
        ip_address = None
    user_agent = request.META.get('HTTP_USER_AGENT', '')[:512]
    return ip_address, user_agent


def create_login_session(user, request):
    key = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(key.encode()).hexdigest()
    ip_address, user_agent = _request_metadata(request)
    now = timezone.now()

    with transaction.atomic():
        session = UserSession.objects.create(
            user=user,
            token_hash=token_hash,
            created_at=now,
            last_used_at=now,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        LoginHistory.objects.create(
            user=user,
            created_at=now,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        stale_ids = list(
            LoginHistory.objects.filter(user=user)
            .order_by('-created_at', '-id')
            .values_list('id', flat=True)[LOGIN_HISTORY_LIMIT:]
        )
        if stale_ids:
            LoginHistory.objects.filter(pk__in=stale_ids).delete()

    return key, session
