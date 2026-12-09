from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from Backend.models import LoginHistory, UserSession
from Backend.serializers import LoginHistorySerializer, UserSessionSerializer


@api_view(['GET'])
def active_sessions(request):
    sessions = UserSession.objects.filter(user=request.user)
    serializer = UserSessionSerializer(
        sessions,
        many=True,
        context={'current_session_id': request.auth.pk},
    )
    return Response(serializer.data)


@api_view(['DELETE'])
def revoke_session(request, session_id):
    session = get_object_or_404(UserSession, pk=session_id, user=request.user)
    revoked_current = session.pk == request.auth.pk
    session.delete()
    return Response({'revoked_current': revoked_current})


@api_view(['DELETE'])
def revoke_other_sessions(request):
    revoked_count, _ = UserSession.objects.filter(user=request.user).exclude(
        pk=request.auth.pk,
    ).delete()
    return Response({'revoked_count': revoked_count})


@api_view(['GET'])
def login_history(request):
    events = LoginHistory.objects.filter(user=request.user).order_by('-created_at', '-id')[:100]
    return Response(LoginHistorySerializer(events, many=True).data)
