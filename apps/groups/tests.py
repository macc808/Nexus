import json
from io import BytesIO
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from PIL import Image

from apps.posts.models import Post

from .models import Group, GroupMember

User = get_user_model()


def make_test_image():
    image = Image.new('RGB', (2, 2), color='blue')
    content = BytesIO()
    image.save(content, format='PNG')
    return SimpleUploadedFile(
        'private.png',
        content.getvalue(),
        content_type='image/png',
    )


class GroupApiTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='owner', password='test-password')
        self.member = User.objects.create_user(username='member', password='test-password')
        self.outsider = User.objects.create_user(username='outsider', password='test-password')
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse('groups_api'),
            data=json.dumps({'name': 'Garden Club', 'description': 'Plants and more'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 201)
        self.group = Group.objects.get(slug='garden-club')

    def test_owner_is_admin_and_only_members_can_read_group_posts(self):
        membership = GroupMember.objects.get(group=self.group, user=self.owner)
        self.assertEqual(membership.role, GroupMember.Role.ADMIN)
        post_response = self.client.post(
            reverse('group_posts_api', args=[self.group.slug]),
            data=json.dumps({'title': 'Welcome', 'text': 'First post'}),
            content_type='application/json',
        )
        self.assertEqual(post_response.status_code, 201)
        post = Post.objects.get(group=self.group)

        self.client.force_login(self.outsider)
        self.assertEqual(
            self.client.get(reverse('group_posts_api', args=[self.group.slug])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('post_comments_api', args=[post.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('posts_api')).json()['recommendations'],
            [],
        )
        detail = self.client.get(
            reverse('group_detail_api', args=[self.group.slug])
        ).json()
        self.assertEqual(detail['members'], [])

        join_response = self.client.post(
            reverse('group_membership_api', args=[self.group.slug]),
            data=json.dumps({'action': 'join'}),
            content_type='application/json',
        )
        self.assertEqual(join_response.status_code, 200)
        self.assertEqual(
            self.client.get(reverse('group_posts_api', args=[self.group.slug])).json()['posts'][0]['id'],
            post.pk,
        )

    def test_members_can_publish_and_admins_can_moderate_posts_and_members(self):
        GroupMember.objects.create(group=self.group, user=self.member)
        self.client.force_login(self.member)
        created = self.client.post(
            reverse('group_posts_api', args=[self.group.slug]),
            data=json.dumps({'title': 'A member post'}),
            content_type='application/json',
        )
        self.assertEqual(created.status_code, 201)
        post_id = created.json()['post']['id']
        self.assertEqual(Post.objects.get(pk=post_id).group, self.group)

        self.client.force_login(self.outsider)
        self.assertEqual(
            self.client.delete(
                reverse('group_post_detail_api', args=[self.group.slug, post_id])
            ).status_code,
            403,
        )

        self.client.force_login(self.owner)
        removed = self.client.post(
            reverse('group_membership_api', args=[self.group.slug]),
            data=json.dumps({'action': 'remove', 'username': 'member'}),
            content_type='application/json',
        )
        self.assertEqual(removed.status_code, 200)
        self.assertFalse(
            GroupMember.objects.filter(group=self.group, user=self.member).exists()
        )
        deleted = self.client.delete(
            reverse('group_post_detail_api', args=[self.group.slug, post_id])
        )
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(Post.objects.filter(pk=post_id).exists())

    def test_group_admin_can_edit_posts_but_regular_members_cannot(self):
        GroupMember.objects.create(group=self.group, user=self.member)
        regular = User.objects.create_user(username='regular', password='test-password')
        GroupMember.objects.create(group=self.group, user=regular)
        post = Post.objects.create(
            author=self.member,
            group=self.group,
            title='Original',
        )
        post_url = reverse('post_detail_api', args=[post.pk])

        self.client.force_login(regular)
        denied = self.client.patch(
            post_url,
            data=json.dumps({'title': 'Changed by admin'}),
            content_type='application/json',
        )
        self.assertEqual(denied.status_code, 403)

        self.client.force_login(self.owner)
        edited = self.client.patch(
            post_url,
            data=json.dumps({'title': 'Changed by admin'}),
            content_type='application/json',
        )
        self.assertEqual(edited.status_code, 200)
        post.refresh_from_db()
        self.assertEqual(post.title, 'Changed by admin')

    def test_group_post_images_are_only_served_to_members(self):
        GroupMember.objects.create(group=self.group, user=self.member)
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                post = Post.objects.create(
                    author=self.owner,
                    group=self.group,
                    title='A protected photo',
                    image=make_test_image(),
                )
                image_url = reverse('post_image_api', args=[post.pk])
                self.client.force_login(self.outsider)
                self.assertEqual(self.client.get(image_url).status_code, 403)
                self.client.force_login(self.member)
                image_response = self.client.get(image_url)
                try:
                    self.assertEqual(image_response.status_code, 200)
                finally:
                    image_response.close()

    def test_group_settings_are_owner_only(self):
        self.client.force_login(self.member)
        response = self.client.patch(
            reverse('group_detail_api', args=[self.group.slug]),
            data=json.dumps({'description': 'Changed'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 403)
        self.group.refresh_from_db()
        self.assertEqual(self.group.description, 'Plants and more')

    def test_group_slugs_are_unique(self):
        Group.objects.create(name='Garden Club', owner=self.member)
        self.assertEqual(Group.objects.filter(slug__startswith='garden-club').count(), 2)
