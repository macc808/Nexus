from django.db import models
from django.conf import settings
from django.db.models import Q


class Review(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reviews',
    )
    post = models.ForeignKey(
        'posts.Post',
        on_delete=models.CASCADE,
        related_name='reviews',
        null=True,
        blank=True,
    )
    group = models.ForeignKey(
        'groups.Group',
        on_delete=models.CASCADE,
        related_name='reviews',
        null=True,
        blank=True,
    )
    rating = models.PositiveSmallIntegerField()
    text = models.TextField(max_length=2000, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(post__isnull=False, group__isnull=True)
                    | Q(post__isnull=True, group__isnull=False)
                ),
                name='review_has_exactly_one_target',
            ),
            models.CheckConstraint(
                condition=Q(rating__gte=1, rating__lte=5),
                name='review_rating_between_one_and_five',
            ),
            models.UniqueConstraint(
                fields=['user', 'post'],
                condition=Q(post__isnull=False),
                name='unique_user_post_review',
            ),
            models.UniqueConstraint(
                fields=['user', 'group'],
                condition=Q(group__isnull=False),
                name='unique_user_group_review',
            ),
        ]

    def __str__(self):
        target = self.post or self.group
        return f'{self.user} rated {target} {self.rating}/5'
