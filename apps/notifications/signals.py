from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.posts.models import PostComment, PostLike
from apps.profiles.models import FriendRequest

from .models import Notification, NotificationPreference


def _notify(user, actor, kind, message, target_type, target_id, preference_field):
    if user.pk == actor.pk:
        return
    preferences, _ = NotificationPreference.objects.get_or_create(user=user)
    if getattr(preferences, preference_field):
        Notification.objects.create(
            user=user,
            actor=actor,
            kind=kind,
            message=message[:255],
            target_type=target_type,
            target_id=target_id,
        )


@receiver(post_save, sender=FriendRequest)
def notify_friend_request(sender, instance, created, **kwargs):
    if created or 'status' in (kwargs.get('update_fields') or ()):
        if instance.status == FriendRequest.Status.PENDING:
            _notify(
                instance.receiver,
                instance.sender,
                Notification.Kind.FRIEND_REQUEST,
                f'{instance.sender.username} sent you a friend request.',
                'friend_request',
                instance.pk,
                'friend_requests',
            )


@receiver(post_save, sender=PostLike)
def notify_post_like(sender, instance, created, **kwargs):
    if created:
        _notify(
            instance.post.author,
            instance.user,
            Notification.Kind.LIKE,
            f'{instance.user.username} liked your post.',
            'post',
            instance.post_id,
            'likes',
        )


@receiver(post_save, sender=PostComment)
def notify_post_comment(sender, instance, created, **kwargs):
    if created:
        _notify(
            instance.post.author,
            instance.author,
            Notification.Kind.COMMENT,
            f'{instance.author.username} commented on your post.',
            'post',
            instance.post_id,
            'comments',
        )


