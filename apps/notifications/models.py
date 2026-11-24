from django.db import models
from django.conf import settings


class NotificationPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notification_preferences',
    )
    friend_requests = models.BooleanField(default=True)
    likes = models.BooleanField(default=True)
    comments = models.BooleanField(default=True)

    def __str__(self):
        return f'Notification preferences for {self.user}'


class Notification(models.Model):
    class Kind(models.TextChoices):
        FRIEND_REQUEST = 'friend_request', 'Friend request'
        LIKE = 'like', 'Like'
        COMMENT = 'comment', 'Comment'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications_sent',
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    message = models.CharField(max_length=255)
    target_type = models.CharField(max_length=30, blank=True, default='')
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return f'{self.user}: {self.message}'
