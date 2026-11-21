import json
from io import BytesIO
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.test import override_settings
from django.test.client import MULTIPART_CONTENT
from django.urls import reverse
from PIL import Image

from apps.posts.models import Post
from .models import Follow, FriendRequest, Profile

User = get_user_model()


def make_test_image():
    image = Image.new('RGB', (2, 2), color='green')
    content = BytesIO()
    image.save(content, format='PNG')
    return SimpleUploadedFile(
        'avatar.png',
        content.getvalue(),
        content_type='image/png',
    )


class ProfileApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice',
            email='alice@example.test',
            password='test-password',
        )
        self.profile = Profile.objects.get(user=self.user)
        self.api_url = reverse('profile_api', args=[self.user.username])

    def test_profile_is_created_for_new_user(self):
        self.assertEqual(self.profile.bio, '')

    def test_profile_api_returns_posts_and_activity(self):
        Post.objects.create(author=self.user, text='Hello Nexus')

        response = self.client.get(self.api_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['profile']['username'], 'alice')
        self.assertEqual(response.json()['profile']['email'], '')
        self.assertEqual(response.json()['posts'][0]['text'], 'Hello Nexus')
        self.assertEqual(response.json()['friends'], [])
        self.assertEqual(len(response.json()['activity']), 2)

    def test_owner_can_update_profile(self):
        self.client.force_login(self.user)

        response = self.client.patch(
            self.api_url,
            data=json.dumps(
                {'bio': 'Hello there', 'avatar_url': 'https://example.com/avatar.png'}
            ),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.bio, 'Hello there')
        self.assertEqual(self.profile.avatar_url, 'https://example.com/avatar.png')
        self.assertEqual(response.json()['profile']['email'], 'alice@example.test')

    def test_owner_can_upload_profile_photo(self):
        self.client.force_login(self.user)
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    self.api_url,
                    {
                        'bio': 'Hello there',
                        'avatar': make_test_image(),
                    },
                    content_type=MULTIPART_CONTENT,
                )

        self.assertEqual(response.status_code, 200)
        self.profile.refresh_from_db()
        self.assertTrue(self.profile.avatar.name.startswith('profiles/avatars/'))
        self.assertIn('/media/profiles/avatars/', response.json()['profile']['avatar_url'])

    def test_other_user_cannot_update_profile(self):
        other_user = User.objects.create_user(username='bob', password='test-password')
        self.client.force_login(other_user)

        response = self.client.patch(
            self.api_url,
            data=json.dumps({'bio': 'Not allowed'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 403)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.bio, '')

    def test_anonymous_user_cannot_update_profile(self):
        response = self.client.patch(
            self.api_url,
            data=json.dumps({'bio': 'Not allowed'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 401)

    def test_profile_update_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        client.get(self.api_url)

        response = client.patch(
            self.api_url,
            data=json.dumps({'bio': 'Missing CSRF token'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 403)

    def test_unknown_profile_returns_json_404(self):
        response = self.client.get(reverse('profile_api', args=['missing']))

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()['error'], 'Profile not found.')


class ConnectionsApiTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice', password='test-password')
        self.bob = User.objects.create_user(username='bob', password='test-password')
        self.url = reverse('connections_api', args=[self.bob.username])

    def post_action(self, action):
        return self.client.post(
            self.url,
            data=json.dumps({'action': action}),
            content_type='application/json',
        )

    def test_friend_request_can_be_accepted_and_appears_in_both_profiles(self):
        self.client.force_login(self.alice)
        response = self.post_action('request')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            FriendRequest.objects.get(sender=self.alice, receiver=self.bob).status,
            FriendRequest.Status.PENDING,
        )

        self.client.force_login(self.bob)
        response = self.client.post(
            reverse('connections_api', args=[self.alice.username]),
            data=json.dumps({'action': 'accept'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['friends'], ['bob'])
        self.assertEqual(response.json()['friend_request_status'], 'accepted')
        self.client.force_login(self.alice)
        alice_profile = self.client.get(
            reverse('profile_api', args=[self.alice.username])
        )
        self.assertEqual(alice_profile.json()['friends'], ['bob'])

    def test_follow_and_unfollow_updates_following_and_followers(self):
        self.client.force_login(self.alice)
        response = self.post_action('follow')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['is_following'])
        self.assertEqual(response.json()['followers'], ['alice'])
        self.assertEqual(Follow.objects.count(), 1)

        response = self.post_action('unfollow')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Follow.objects.count(), 0)

    def test_incoming_request_can_be_rejected(self):
        FriendRequest.objects.create(sender=self.alice, receiver=self.bob)
        self.client.force_login(self.bob)

        response = self.client.post(
            reverse('connections_api', args=[self.alice.username]),
            data=json.dumps({'action': 'reject'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            FriendRequest.objects.get(sender=self.alice, receiver=self.bob).status,
            FriendRequest.Status.REJECTED,
        )

    def test_user_cannot_create_connections_with_themselves(self):
        self.client.force_login(self.alice)
        response = self.client.post(
            reverse('connections_api', args=[self.alice.username]),
            data=json.dumps({'action': 'follow'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Follow.objects.count(), 0)

    def test_anonymous_user_cannot_create_connections(self):
        response = self.post_action('request')

        self.assertEqual(response.status_code, 401)
