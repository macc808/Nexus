from django.urls import path

from .api import (
    FriendInvitationApi,
    NotificationDetailApi,
    NotificationPreferencesApi,
    NotificationsApi,
)

urlpatterns = [
    path('', NotificationsApi.as_view(), name='notifications_api'),
    path(
        'friend-invitations/<int:request_id>/',
        FriendInvitationApi.as_view(),
        name='friend_invitation_api',
    ),
    path('preferences/', NotificationPreferencesApi.as_view(), name='notification_preferences_api'),
    path('<int:notification_id>/', NotificationDetailApi.as_view(), name='notification_detail_api'),
]
