import hashlib
from datetime import timedelta

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from Backend.models import UserSession


class SessionTokenAuthentication(BaseAuthentication):
    keyword = b'token'

    def authenticate(self, request):
        auth = get_authorization_header(request).split()
        if not auth:
            return None
        if auth[0].lower() != self.keyword:
            return None
        if len(auth) != 2:
            raise AuthenticationFailed('Invalid token header.')

        try:
            key = auth[1].decode()
        except UnicodeDecodeError as exc:
            raise AuthenticationFailed('Invalid token.') from exc

        token_hash = hashlib.sha256(key.encode()).hexdigest()
        try:
            session = UserSession.objects.select_related('user').get(token_hash=token_hash)
        except UserSession.DoesNotExist as exc:
            raise AuthenticationFailed('Invalid token.') from exc

        if not session.user.is_active:
            raise AuthenticationFailed('User inactive or deleted.')

        now = timezone.now()
        if session.last_used_at is None or session.last_used_at <= now - timedelta(minutes=5):
            UserSession.objects.filter(
                pk=session.pk,
                last_used_at=session.last_used_at,
            ).update(last_used_at=now)
            session.last_used_at = now

        return session.user, session

    def authenticate_header(self, request):
        return 'Token'
