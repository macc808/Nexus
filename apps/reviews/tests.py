from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.groups.models import Group, GroupMember
from apps.posts.models import Post

from .models import Review

User = get_user_model()


class ReviewApiTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='owner', password='test-password')
        self.reviewer = User.objects.create_user(username='reviewer', password='test-password')
        self.outsider = User.objects.create_user(username='outsider', password='test-password')
        self.post = Post.objects.create(author=self.owner, title='Post to review')
        self.group = Group.objects.create(name='Review group', owner=self.owner)
        GroupMember.objects.create(group=self.group, user=self.owner, role=GroupMember.Role.ADMIN)
        self.client.force_login(self.reviewer)
        self.url = reverse('reviews_api')

    def test_review_create_update_aggregation_and_delete_permissions(self):
        created = self.client.post(
            self.url,
            {'post_id': self.post.pk, 'rating': 5, 'text': 'Excellent'},
            content_type='application/json',
        )
        self.assertEqual(created.status_code, 201)
        review_id = created.json()['id']

        updated = self.client.post(
            self.url,
            {'post_id': self.post.pk, 'rating': 4, 'text': 'Still good'},
            content_type='application/json',
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(Review.objects.filter(post=self.post).count(), 1)
        self.assertEqual(updated.json()['rating'], 4)

        listing = self.client.get(self.url, {'post_id': self.post.pk})
        self.assertEqual(listing.json()['average_rating'], 4.0)
        self.client.force_login(self.outsider)
        self.assertEqual(
            self.client.delete(reverse('review_detail_api', args=[review_id])).status_code,
            403,
        )
        self.client.force_login(self.reviewer)
        self.assertEqual(
            self.client.delete(reverse('review_detail_api', args=[review_id])).status_code,
            204,
        )

    def test_public_post_reviews_can_be_read_without_login_but_not_created(self):
        self.client.logout()
        listing = self.client.get(self.url, {'post_id': self.post.pk})
        self.assertEqual(listing.status_code, 200)
        created = self.client.post(
            self.url,
            {'post_id': self.post.pk, 'rating': 5},
            content_type='application/json',
        )
        self.assertEqual(created.status_code, 401)

    def test_community_reviews_require_membership_and_rating_range(self):
        url = f'{self.url}?group_id={self.group.pk}'
        self.assertEqual(self.client.get(url).status_code, 403)
        GroupMember.objects.create(group=self.group, user=self.reviewer)
        created = self.client.post(
            self.url,
            {'group_id': self.group.pk, 'rating': 5, 'text': 'Great group'},
            content_type='application/json',
        )
        self.assertEqual(created.status_code, 201)
        invalid = self.client.post(
            self.url,
            {'group_id': self.group.pk, 'rating': 6},
            content_type='application/json',
        )
        self.assertEqual(invalid.status_code, 400)
