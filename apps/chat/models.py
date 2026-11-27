from django.conf import settings
from django.db import models
from django.db.models import Q

from .storage import PrivateChatStorage

private_chat_storage = PrivateChatStorage()


class Conversation(models.Model):
    class Kind(models.TextChoices):
        DIRECT = 'direct', 'Direct'
        GROUP = 'group', 'Group'

    kind = models.CharField(max_length=10, choices=Kind.choices)
    name = models.CharField(max_length=100, blank=True, default='')
    avatar = models.ImageField(upload_to='chats/groups/', blank=True)
    direct_key = models.CharField(max_length=100, blank=True, default='')
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through='ChatParticipant',
        related_name='conversations',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['direct_key'],
                condition=Q(direct_key__gt=''),
                name='unique_direct_conversation_pair',
            ),
        ]

    def __str__(self):
        return self.name or f'Conversation {self.pk}'


class ChatParticipant(models.Model):
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='chat_memberships',
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    last_read_at = models.DateTimeField(null=True, blank=True)
    is_muted = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['conversation', 'user'],
                name='unique_chat_participant',
            ),
        ]


class Message(models.Model):
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages',
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_messages',
    )
    text = models.TextField(max_length=5000, blank=True, default='')
    attachment = models.FileField(
        upload_to='chats/attachments/%Y/%m/',
        blank=True,
        storage=private_chat_storage,
    )
    attachment_name = models.CharField(max_length=255, blank=True, default='')
    attachment_type = models.CharField(max_length=100, blank=True, default='')
    gif_url = models.URLField(max_length=500, blank=True, default='')
    forwarded_from = models.CharField(max_length=150, blank=True, default='')
    reply_to = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='replies',
    )
    edited_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'pk']
        constraints = [
            models.CheckConstraint(
                condition=(
                    ~models.Q(text='')
                    | ~models.Q(attachment='')
                    | ~models.Q(gif_url='')
                ),
                name='chat_message_has_content',
            ),
        ]

    def __str__(self):
        return f'{self.sender}: {self.text[:40] or self.attachment_name}'


class MessageReaction(models.Model):
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name='reactions',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='chat_message_reactions',
    )
    emoji = models.CharField(max_length=16)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['message', 'user', 'emoji'],
                name='unique_chat_message_reaction',
            ),
        ]


class MessageHidden(models.Model):
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name='hidden_for',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='hidden_chat_messages',
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['message', 'user'],
                name='unique_hidden_chat_message',
            ),
        ]
