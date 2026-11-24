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
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'pk']
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(text='') | ~models.Q(attachment=''),
                name='chat_message_has_text_or_attachment',
            ),
        ]

    def __str__(self):
        return f'{self.sender}: {self.text[:40] or self.attachment_name}'
