from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.profiles.models import FriendRequest

from .models import Notification, NotificationPreference
from .serializers import (
    NotificationPreferenceSerializer,
    NotificationSerializer,
)


class NotificationsApi(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        notifications = Notification.objects.filter(user=request.user)[:50]
        unread_count = Notification.objects.filter(
            user=request.user,
            is_read=False,
        ).count()
        invitations = FriendRequest.objects.filter(
            receiver=request.user,
            status=FriendRequest.Status.PENDING,
        ).select_related('sender')
        return Response({
            'notifications': NotificationSerializer(notifications, many=True).data,
            'unread_count': unread_count,
            'friend_invitations': [
                {
                    'id': invitation.pk,
                    'username': invitation.sender.username,
                    'created_at': invitation.created_at,
                }
                for invitation in invitations
            ],
        })

    def post(self, request):
        updated = Notification.objects.filter(
            user=request.user,
            is_read=False,
        ).update(is_read=True)
        return Response({'marked_read': updated})


class NotificationDetailApi(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, notification_id):
        notification = get_object_or_404(
            Notification,
            pk=notification_id,
            user=request.user,
        )
        notification.is_read = True
        notification.save(update_fields=['is_read'])
        return Response(NotificationSerializer(notification).data)

    def delete(self, request, notification_id):
        notification = get_object_or_404(
            Notification,
            pk=notification_id,
            user=request.user,
        )
        notification.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FriendInvitationApi(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, request_id):
        action = request.data.get('action')
        if not isinstance(action, str) or action not in {'accept', 'reject'}:
            return Response(
                {'error': 'Action must be accept or reject.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invitation = get_object_or_404(
            FriendRequest,
            pk=request_id,
            receiver=request.user,
            status=FriendRequest.Status.PENDING,
        )
        invitation.status = (
            FriendRequest.Status.ACCEPTED
            if action == 'accept'
            else FriendRequest.Status.REJECTED
        )
        invitation.save(update_fields=['status', 'updated_at'])
        Notification.objects.filter(
            user=request.user,
            kind=Notification.Kind.FRIEND_REQUEST,
            target_type='friend_request',
            target_id=invitation.pk,
        ).update(is_read=True)
        return Response({
            'username': invitation.sender.username,
            'status': invitation.status,
        })


class NotificationPreferencesApi(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        preferences, _ = NotificationPreference.objects.get_or_create(
            user=request.user,
        )
        return Response(NotificationPreferenceSerializer(preferences).data)

    def patch(self, request):
        preferences, _ = NotificationPreference.objects.get_or_create(
            user=request.user,
        )
        serializer = NotificationPreferenceSerializer(
            preferences,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
