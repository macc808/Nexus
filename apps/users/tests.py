import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.groups.models import Group
from apps.posts.models import Post, PostComment
from apps.reviews.models import Review

User = get_user_model()


class ReactFrontendTests(TestCase):
    def test_root_and_react_routes_serve_the_built_frontend(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'index.html').write_text(
                '<div id="root">React app</div>',
                encoding='utf-8',
            )
            with override_settings(FRONTEND_BUILD_DIR=Path(directory)):
                for url in ('/', '/chats/', '/communities/example/', '/profiles/alice/'):
                    with self.subTest(url=url):
                        response = self.client.get(url)
                        self.assertEqual(response.status_code, 200)
                        self.assertContains(response, 'React app')

    def test_root_returns_404_when_frontend_build_is_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            with override_settings(FRONTEND_BUILD_DIR=Path(directory)):
                response = self.client.get('/')

        self.assertEqual(response.status_code, 404)


class AdminApiTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='moderator',
            password='test-password',
            is_staff=True,
        )
        self.user = User.objects.create_user(username='member', password='test-password')
        self.post = Post.objects.create(author=self.user, title='Moderated post')
        self.comment = PostComment.objects.create(
            post=self.post,
            author=self.user,
            text='Moderated comment',
        )
        self.group = Group.objects.create(name='Moderated group', owner=self.user)
        self.review = Review.objects.create(
            user=self.user,
            post=self.post,
            rating=1,
            text='Needs review',
        )

    def test_only_staff_can_access_admin_api_and_manage_user_status(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('admin_users_api')).status_code, 403)

        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin_users_api'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('users', response.json())
        suspended = self.client.patch(
            reverse('admin_user_status_api', args=[self.user.pk]),
            data={'is_active': False},
            content_type='application/json',
        )
        self.assertEqual(suspended.status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        protected = self.client.patch(
            reverse('admin_user_status_api', args=[self.admin.pk]),
            data={'is_active': False},
            content_type='application/json',
        )
        self.assertEqual(protected.status_code, 403)

    def test_staff_can_moderate_groups_posts_and_reviews(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('admin_content_api')).status_code, 200)
        self.assertEqual(
            self.client.delete(
                reverse('admin_review_moderation_api', args=[self.review.pk]),
            ).status_code,
            204,
        )
        self.assertFalse(Review.objects.filter(pk=self.review.pk).exists())
        self.assertEqual(
            self.client.delete(
                reverse('admin_comment_moderation_api', args=[self.comment.pk]),
            ).status_code,
            204,
        )
        self.assertFalse(PostComment.objects.filter(pk=self.comment.pk).exists())
        self.assertEqual(
            self.client.delete(
                reverse('admin_post_moderation_api', args=[self.post.pk]),
            ).status_code,
            204,
        )
        self.assertFalse(Post.objects.filter(pk=self.post.pk).exists())
        self.assertEqual(
            self.client.delete(
                reverse('admin_group_moderation_api', args=[self.group.pk]),
            ).status_code,
            204,
        )
        self.assertFalse(Group.objects.filter(pk=self.group.pk).exists())


class AuthenticationRedirectTests(TestCase):
    frontend_url = 'http://localhost:5173/'

    def setUp(self):
        self.user = User.objects.create_user(
            username='social-user',
            password='SecureLoginPass!902',
        )

    def test_login_and_logout_return_to_trusted_frontend(self):
        response = self.client.post(
            reverse('login'),
            {
                'username': self.user.username,
                'password': 'SecureLoginPass!902',
                'next': self.frontend_url,
            },
        )
        self.assertRedirects(
            response,
            self.frontend_url,
            fetch_redirect_response=False,
        )

        response = self.client.get(
            reverse('logout'),
            {'next': self.frontend_url},
        )
        self.assertRedirects(
            response,
            self.frontend_url,
            fetch_redirect_response=False,
        )

    def test_registration_returns_to_frontend_and_rejects_untrusted_redirects(self):
        response = self.client.post(
            reverse('register'),
            {
                'username': 'new-social-user',
                'password1': 'SecureRegisterPass!902',
                'password2': 'SecureRegisterPass!902',
                'next': self.frontend_url,
            },
        )
        self.assertRedirects(
            response,
            self.frontend_url,
            fetch_redirect_response=False,
        )

        self.client.logout()
        response = self.client.post(
            reverse('login'),
            {
                'username': self.user.username,
                'password': 'SecureLoginPass!902',
                'next': 'https://attacker.example/',
            },
        )
        self.assertRedirects(
            response,
            reverse('home'),
            fetch_redirect_response=False,
        )
