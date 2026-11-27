import json
import tempfile
from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from PIL import Image

from apps.profiles.models import Follow, FriendRequest

from .models import Post, PostComment, PostLike

User = get_user_model()


def make_test_image():
    image = Image.new('RGB', (2, 2), color='blue')
    content = BytesIO()
    image.save(content, format='PNG')
    return SimpleUploadedFile(
        'post.png',
        content.getvalue(),
        content_type='image/png',
    )


class PostsApiTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice', password='test-password')
        self.bob = User.objects.create_user(username='bob', password='test-password')
        self.carol = User.objects.create_user(username='carol', password='test-password')
        self.feed_url = reverse('posts_api')

    def post_json(self, url, data):
        return self.client.post(
            url,
            data=json.dumps(data),
            content_type='application/json',
        )

    def test_authenticated_user_can_create_status_post(self):
        self.client.force_login(self.alice)

        response = self.post_json(
            self.feed_url,
            {'title': 'First post', 'text': 'Hello, Nexus!'},
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['post']['title'], 'First post')
        self.assertEqual(response.json()['post']['text'], 'Hello, Nexus!')
        self.assertEqual(Post.objects.get().author, self.alice)

    def test_post_requires_a_title(self):
        self.client.force_login(self.alice)

        response = self.post_json(
            self.feed_url,
            {'text': 'A post without a title'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('title', response.json()['errors'])

    def test_authors_can_edit_and_delete_posts_but_others_cannot(self):
        post = Post.objects.create(
            author=self.alice,
            title='Original title',
            text='Original text',
        )
        self.client.force_login(self.alice)
        edited = self.client.patch(
            reverse('post_detail_api', args=[post.pk]),
            data=json.dumps({'title': 'Updated title', 'text': 'Updated text'}),
            content_type='application/json',
        )
        self.assertEqual(edited.status_code, 200)
        post.refresh_from_db()
        self.assertEqual(post.title, 'Updated title')
        self.assertEqual(post.text, 'Updated text')

        self.client.force_login(self.bob)
        self.assertEqual(
            self.client.delete(reverse('post_detail_api', args=[post.pk])).status_code,
            403,
        )
        self.client.force_login(self.alice)
        self.assertEqual(
            self.client.delete(reverse('post_detail_api', args=[post.pk])).status_code,
            200,
        )
        self.assertFalse(Post.objects.filter(pk=post.pk).exists())

    def test_home_composer_has_title_body_and_image_upload_fields(self):
        self.client.force_login(self.alice)

        response = self.client.get(reverse('legacy_home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Title')
        self.assertContains(response, 'Body text')
        self.assertContains(response, 'Image')
        self.assertNotContains(response, 'Post type')
        self.assertNotContains(response, 'Media url')
        self.assertNotContains(response, 'Link url')

    def test_image_post_accepts_an_uploaded_photo(self):
        self.client.force_login(self.alice)
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    self.feed_url,
                    {
                        'title': 'A photo',
                        'text': 'A photo',
                        'image': make_test_image(),
                    },
                )

        self.assertEqual(response.status_code, 201)
        post = Post.objects.get()
        self.assertTrue(post.image.name.startswith('posts/images/'))
        self.assertEqual(
            response.json()['post']['media_url'],
            reverse('post_image_api', args=[post.pk]),
        )

    def test_feed_contains_own_friend_and_followed_posts_only(self):
        own_post = Post.objects.create(author=self.alice, text='Own')
        friend_post = Post.objects.create(author=self.bob, text='Friend')
        followed_post = Post.objects.create(author=self.carol, text='Followed')
        recommended_post = Post.objects.create(
            author=User.objects.create_user(username='dave'),
            text='Other',
        )
        FriendRequest.objects.create(
            sender=self.alice,
            receiver=self.bob,
            status=FriendRequest.Status.ACCEPTED,
        )
        Follow.objects.create(follower=self.alice, followed=self.carol)
        self.client.force_login(self.alice)

        response = self.client.get(self.feed_url)

        post_ids = {post['id'] for post in response.json()['posts']}
        recommended_ids = {
            post['id'] for post in response.json()['recommendations']
        }
        self.assertEqual(response.status_code, 200)
        self.assertEqual(post_ids, {own_post.pk, friend_post.pk, followed_post.pk})
        self.assertEqual(recommended_ids, {recommended_post.pk})

    def test_feed_posts_are_ordered_newest_first(self):
        older_post = Post.objects.create(author=self.alice, text='Older')
        newer_post = Post.objects.create(author=self.alice, text='Newer')
        Post.objects.filter(pk=older_post.pk).update(
            created_at=timezone.now() - timedelta(days=1),
        )
        self.client.force_login(self.alice)

        response = self.client.get(self.feed_url)

        self.assertEqual(
            [post['id'] for post in response.json()['posts']],
            [newer_post.pk, older_post.pk],
        )

    def test_like_is_idempotent_and_can_be_removed(self):
        post = Post.objects.create(author=self.bob, text='Like me')
        self.client.force_login(self.alice)
        url = reverse('post_like_api', args=[post.pk])

        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(PostLike.objects.filter(post=post, user=self.alice).count(), 1)

        response = self.client.delete(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(PostLike.objects.filter(post=post).count(), 0)

    def test_comment_can_be_added_and_listed(self):
        post = Post.objects.create(author=self.bob, text='Comment on me')
        self.client.force_login(self.alice)
        url = reverse('post_comments_api', args=[post.pk])

        response = self.post_json(url, {'text': 'Nice post'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(PostComment.objects.get(post=post).text, 'Nice post')

        comments_response = self.client.get(url)
        self.assertEqual(comments_response.json()['comments'][0]['text'], 'Nice post')

    def test_repost_is_added_to_the_author_feed_and_cannot_be_duplicated(self):
        original = Post.objects.create(author=self.bob, text='Original post')
        self.client.force_login(self.alice)
        url = reverse('post_repost_api', args=[original.pk])

        response = self.post_json(url, {'text': ''})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Post.objects.get(author=self.alice).repost_of, original)
        self.assertEqual(self.post_json(url, {'text': ''}).status_code, 409)
