import json
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from apps.chat.models import ChatParticipant, Conversation, Message

User = get_user_model()


class ChatApiTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice', password='test-password')
        self.bob = User.objects.create_user(username='bob', password='test-password')
        self.outsider = User.objects.create_user(username='outsider', password='test-password')
        self.client.force_login(self.alice)
        self.chats_url = reverse('conversations_api')

    def post_json(self, url, data):
        return self.client.post(
            url,
            data=json.dumps(data),
            content_type='application/json',
        )

    def test_direct_chat_is_unique_and_history_is_private(self):
        first = self.post_json(
            self.chats_url,
            {'kind': 'direct', 'username': 'bob'},
        )
        self.client.force_login(self.bob)
        second = self.client.post(
            self.chats_url,
            data=json.dumps({'kind': 'direct', 'username': 'alice'}),
            content_type='application/json',
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        conversation_id = first.json()['conversation']['id']
        self.assertEqual(second.json()['conversation']['id'], conversation_id)
        self.assertEqual(ChatParticipant.objects.filter(conversation_id=conversation_id).count(), 2)

        self.client.force_login(self.alice)
        message_url = reverse(
            'conversation_messages_api',
            args=[conversation_id],
        )
        sent = self.post_json(message_url, {'text': 'Hello privately'})
        self.assertEqual(sent.status_code, 201)
        self.assertEqual(Message.objects.get().text, 'Hello privately')
        self.assertEqual(len(self.client.get(message_url).json()['messages']), 1)

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(message_url).status_code, 403)
        self.assertEqual(
            self.post_json(message_url, {'text': 'intrusion'}).status_code,
            403,
        )

    def test_group_chat_requires_and_adds_all_participants(self):
        response = self.post_json(
            self.chats_url,
            {
                'kind': 'group',
                'name': 'Project team',
                'participants': ['bob', 'outsider'],
            },
        )
        self.assertEqual(response.status_code, 201)
        conversation = Conversation.objects.get()
        self.assertEqual(conversation.kind, Conversation.Kind.GROUP)
        self.assertEqual(conversation.participants.count(), 3)
        self.assertEqual(
            self.client.post(
                self.chats_url,
                data=json.dumps({
                    'kind': 'group',
                    'name': 'Too small',
                    'participants': ['bob'],
                }),
                content_type='application/json',
            ).status_code,
            400,
        )

    def test_message_attachments_are_saved_and_extension_checked(self):
        conversation = Conversation.objects.create(kind=Conversation.Kind.DIRECT)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=conversation, user=self.alice),
            ChatParticipant(conversation=conversation, user=self.bob),
        ])
        message_url = reverse(
            'conversation_messages_api',
            args=[conversation.pk],
        )
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(
                MEDIA_ROOT=media_root,
                PRIVATE_CHAT_MEDIA_ROOT=media_root,
            ):
                response = self.client.post(
                    message_url,
                    {
                        'text': '',
                        'attachment': SimpleUploadedFile(
                            'photo.png',
                            b'image bytes',
                            content_type='image/png',
                        ),
                    },
                )
                self.assertEqual(response.status_code, 201)
                message = Message.objects.get()
                self.assertTrue(message.attachment.name.startswith('chats/attachments/'))
                attachment_url = response.json()['message']['attachment_url']
                self.assertEqual(self.client.get(attachment_url).status_code, 200)
                self.assertEqual(
                    message.attachment.storage.location,
                    media_root,
                )

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(attachment_url).status_code, 403)
        self.client.force_login(self.alice)
        rejected = self.client.post(
            message_url,
            {
                'text': 'bad file',
                'attachment': SimpleUploadedFile(
                    'script.exe',
                    b'not allowed',
                    content_type='application/octet-stream',
                ),
            },
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(Message.objects.count(), 1)


class ChatWebSocketTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.alice = User.objects.create_user(username='alice', password='test-password')
        self.bob = User.objects.create_user(username='bob', password='test-password')
        self.outsider = User.objects.create_user(username='outsider', password='test-password')
        self.conversation = Conversation.objects.create(kind=Conversation.Kind.DIRECT)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=self.conversation, user=self.alice),
            ChatParticipant(conversation=self.conversation, user=self.bob),
        ])

    async def test_authenticated_member_receives_live_messages(self):
        from channels.layers import get_channel_layer
        from channels.routing import URLRouter
        from channels.testing import WebsocketCommunicator

        from .routing import websocket_urlpatterns

        communicator = WebsocketCommunicator(
            URLRouter(websocket_urlpatterns),
            f'/ws/chats/{self.conversation.pk}/',
        )
        communicator.scope['user'] = self.alice
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        await get_channel_layer().group_send(
            f'chat_{self.conversation.pk}',
            {
                'type': 'chat_message',
                'message': {'id': 1, 'text': 'live'},
            },
        )
        self.assertEqual(
            await communicator.receive_json_from(),
            {'type': 'message', 'message': {'id': 1, 'text': 'live'}},
        )
        await communicator.disconnect()

    async def test_non_participant_cannot_connect_to_chat(self):
        from channels.routing import URLRouter
        from channels.testing import WebsocketCommunicator

        from .routing import websocket_urlpatterns

        communicator = WebsocketCommunicator(
            URLRouter(websocket_urlpatterns),
            f'/ws/chats/{self.conversation.pk}/',
        )
        communicator.scope['user'] = self.outsider
        connected, close_code = await communicator.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)
