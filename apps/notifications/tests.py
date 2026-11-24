from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.chat.models import ChatParticipant, Conversation, Message
from apps.posts.models import Post, PostComment, PostLike
from apps.profiles.models import FriendRequest

from .models import Notification

User = get_user_model()


class NotificationApiTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice', password='test-password')
        self.bob = User.objects.create_user(username='bob', password='test-password')
        self.client.force_login(self.alice)

    def test_social_events_create_notifications_and_read_state_is_private(self):
        FriendRequest.objects.create(sender=self.bob, receiver=self.alice)
        post = Post.objects.create(author=self.alice, title='A post')
        PostLike.objects.create(post=post, user=self.bob)
        PostComment.objects.create(post=post, author=self.bob, text='Nice!')

        conversation = Conversation.objects.create(kind=Conversation.Kind.DIRECT)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=conversation, user=self.alice),
            ChatParticipant(conversation=conversation, user=self.bob),
        ])
        Message.objects.create(
            conversation=conversation,
            sender=self.bob,
            text='Hello',
        )

        response = self.client.get(reverse('notifications_api'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['unread_count'], 3)
        self.assertEqual(
            {item['kind'] for item in response.json()['notifications']},
            {'friend_request', 'like', 'comment'},
        )
        self.assertFalse(
            Notification.objects.filter(
                user=self.alice,
                kind='message',
            ).exists(),
        )

        notification = Notification.objects.filter(user=self.alice).first()
        self.client.force_login(self.bob)
        self.assertEqual(
            self.client.patch(
                reverse('notification_detail_api', args=[notification.pk]),
                data='{}',
                content_type='application/json',
            ).status_code,
            404,
        )

    def test_preferences_suppress_selected_events_and_bulk_read_updates_only_user(self):
        response = self.client.patch(
            reverse('notification_preferences_api'),
            data={'likes': False},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        post = Post.objects.create(author=self.alice, title='A post')
        PostLike.objects.create(post=post, user=self.bob)
        self.assertFalse(Notification.objects.filter(user=self.alice).exists())

        FriendRequest.objects.create(sender=self.bob, receiver=self.alice)
        response = self.client.post(reverse('notifications_api'))
        self.assertEqual(response.json()['marked_read'], 1)
        self.assertTrue(Notification.objects.get(user=self.alice).is_read)

    def test_friend_invitations_can_be_accepted_or_rejected_from_the_api(self):
        invitation = FriendRequest.objects.create(
            sender=self.bob,
            receiver=self.alice,
        )
        response = self.client.get(reverse('notifications_api'))
        self.assertEqual(
            response.json()['friend_invitations'][0]['username'],
            self.bob.username,
        )
        accepted = self.client.post(
            reverse('friend_invitation_api', args=[invitation.pk]),
            {'action': 'accept'},
            content_type='application/json',
        )
        self.assertEqual(accepted.status_code, 200)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, FriendRequest.Status.ACCEPTED)

    def test_friend_invitation_can_be_rejected(self):
        invitation = FriendRequest.objects.create(
            sender=self.alice,
            receiver=self.bob,
        )
        self.client.force_login(self.bob)

        invalid = self.client.post(
            reverse('friend_invitation_api', args=[invitation.pk]),
            {'action': []},
            content_type='application/json',
        )
        self.assertEqual(invalid.status_code, 400)

        rejected = self.client.post(
            reverse('friend_invitation_api', args=[invitation.pk]),
            {'action': 'reject'},
            content_type='application/json',
        )

        self.assertEqual(rejected.status_code, 200)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, FriendRequest.Status.REJECTED)
