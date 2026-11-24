from rest_framework import serializers

from .models import Notification, NotificationPreference


class NotificationSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(
        source='actor.username',
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Notification
        fields = (
            'id',
            'actor',
            'kind',
            'message',
            'target_type',
            'target_id',
            'is_read',
            'created_at',
        )
        read_only_fields = fields


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = ('friend_requests', 'likes', 'comments')
