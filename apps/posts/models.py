from django.conf import settings
from django.db import models


class Post(models.Model):
    class Type(models.TextChoices):
        STATUS = 'status', 'Status'
        IMAGE = 'image', 'Image'
        VIDEO = 'video', 'Video'
        LINK = 'link', 'Link'

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='posts',
    )
    post_type = models.CharField(
        max_length=10,
        choices=Type.choices,
        default=Type.STATUS,
    )
    title = models.CharField(max_length=300, blank=True, default='')
    text = models.TextField(blank=True, default='', max_length=5000)
    media_url = models.URLField(blank=True, default='')
    link_url = models.URLField(blank=True, default='')
    image = models.ImageField(
        upload_to='posts/images/',
        blank=True,
    )
    group = models.ForeignKey(
        'groups.Group',
        on_delete=models.CASCADE,
        blank=True,
        null=True,
        related_name='posts',
    )
    repost_of = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        blank=True,
        null=True,
        related_name='reposts',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['author', 'repost_of'],
                condition=models.Q(repost_of__isnull=False),
                name='unique_user_repost',
            ),
        ]

    def __str__(self):
        return f'{self.author}: {self.title or self.text[:40]}'


class PostLike(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='likes')
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='post_likes',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['post', 'user'],
                name='unique_post_like',
            ),
        ]


class PostComment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='post_comments',
    )
    text = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.author}: {self.text[:40]}'
