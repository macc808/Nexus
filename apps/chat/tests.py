import json
import os
import tempfile
from io import BytesIO, StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import (
    TestCase,
    TransactionTestCase,
    override_settings,
)
from django.test.client import MULTIPART_CONTENT
from django.urls import reverse
from PIL import Image

from apps.chat.models import ChatParticipant, Conversation, Message
from apps.profiles.models import Profile
from SocialNet.secret_store import decrypt_secret, encrypt_secret, load_secret

User = get_user_model()


def make_group_avatar():
    image = Image.new('RGB', (2, 2), color='blue')
    content = BytesIO()
    image.save(content, format='PNG')
    return SimpleUploadedFile(
        'group.png',
        content.getvalue(),
        content_type='image/png',
    )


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

        self.client.force_login(self.bob)
        conversation_url = f'{self.chats_url}'
        self.assertEqual(
            self.client.get(conversation_url).json()['conversations'][0]['unread_count'],
            1,
        )
        self.assertEqual(len(self.client.get(message_url).json()['messages']), 1)
        self.assertEqual(
            self.client.get(conversation_url).json()['conversations'][0]['unread_count'],
            0,
        )

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(message_url).status_code, 403)
        self.assertEqual(
            self.post_json(message_url, {'text': 'intrusion'}).status_code,
            403,
        )

    def test_group_chat_adds_all_participants_and_allows_one_other(self):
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
        one_other_response = self.post_json(
            self.chats_url,
            {
                'kind': 'group',
                'name': 'Pair chat',
                'participants': ['bob'],
            },
        )
        self.assertEqual(one_other_response.status_code, 201)
        self.assertEqual(
            Conversation.objects.get(pk=one_other_response.json()['conversation']['id'])
            .participants.count(),
            2,
        )

    def test_group_chat_can_use_an_automatic_name(self):
        response = self.post_json(
            self.chats_url,
            {
                'kind': 'group',
                'participants': ['bob'],
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json()['conversation']['name'],
            '@bob',
        )

    def test_group_chat_rejects_the_current_user_as_another_participant(self):
        response = self.post_json(
            self.chats_url,
            {
                'kind': 'group',
                'name': '',
                'participants': ['alice', 'bob', 'outsider'],
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Conversation.objects.exists())

    def test_group_settings_can_rename_upload_photo_add_members_and_leave(self):
        created = self.post_json(
            self.chats_url,
            {
                'kind': 'group',
                'name': 'Project team',
                'participants': ['bob'],
            },
        )
        conversation_id = created.json()['conversation']['id']
        settings_url = reverse(
            'conversation_settings_api',
            args=[conversation_id],
        )

        details = self.client.get(settings_url)
        self.assertEqual(details.status_code, 200)
        self.assertEqual(details.json()['group']['member_count'], 2)
        self.assertEqual(
            details.json()['group']['shared_content'],
            {'photos': 0, 'videos': 0, 'files': 0, 'gifs': 0},
        )
        self.assertEqual(
            {member['username'] for member in details.json()['group']['members']},
            {'alice', 'bob'},
        )
        self.assertFalse(details.json()['group']['is_muted'])

        muted = self.client.patch(
            settings_url,
            data=json.dumps({'muted': True}),
            content_type='application/json',
        )
        self.assertEqual(muted.status_code, 200)
        self.assertTrue(muted.json()['group']['is_muted'])
        chat_list = self.client.get(self.chats_url).json()['conversations']
        self.assertTrue(
            next(
                conversation
                for conversation in chat_list
                if conversation['id'] == conversation_id
            )['is_muted'],
        )

        renamed = self.client.patch(
            settings_url,
            data=json.dumps({'name': 'Updated team'}),
            content_type='application/json',
        )
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()['group']['name'], 'Updated team')
        self.assertTrue(renamed.json()['group']['is_muted'])

        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                uploaded = self.client.patch(
                    settings_url,
                    {'name': 'Updated team', 'avatar': make_group_avatar()},
                    content_type=MULTIPART_CONTENT,
                )
        self.assertEqual(uploaded.status_code, 200)
        conversation = Conversation.objects.get(pk=conversation_id)
        self.assertTrue(conversation.avatar.name.startswith('chats/groups/'))
        self.assertIn('/media/chats/groups/', uploaded.json()['group']['avatar_url'])

        added = self.post_json(
            settings_url,
            {'participants': ['outsider']},
        )
        self.assertEqual(added.status_code, 200)
        self.assertEqual(added.json()['group']['member_count'], 3)

        self.client.force_login(self.bob)
        self.assertEqual(self.client.delete(settings_url).status_code, 200)
        self.assertFalse(
            ChatParticipant.objects.filter(
                conversation_id=conversation_id,
                user=self.bob,
            ).exists(),
        )
        self.assertTrue(Conversation.objects.filter(pk=conversation_id).exists())

    def test_direct_chat_info_is_private_and_mute_is_per_participant(self):
        created = self.post_json(
            self.chats_url,
            {'kind': 'direct', 'username': 'bob'},
        )
        conversation_id = created.json()['conversation']['id']
        settings_url = reverse(
            'conversation_settings_api',
            args=[conversation_id],
        )
        Profile.objects.update_or_create(
            user=self.bob,
            defaults={'avatar_url': 'https://example.com/bob.png'},
        )
        Message.objects.create(
            conversation_id=conversation_id,
            sender=self.bob,
            gif_url='https://media1.giphy.com/media/example/giphy.gif',
        )

        details = self.client.get(settings_url)
        self.assertEqual(details.status_code, 200)
        self.assertEqual(details.json()['chat']['username'], 'bob')
        self.assertEqual(
            details.json()['chat']['avatar_url'],
            'https://example.com/bob.png',
        )
        conversation_list = self.client.get(self.chats_url).json()['conversations']
        self.assertEqual(
            conversation_list[0]['avatar_url'],
            'https://example.com/bob.png',
        )
        self.assertEqual(
            details.json()['chat']['shared_content'],
            {'photos': 0, 'videos': 0, 'files': 0, 'gifs': 1},
        )

        muted = self.client.patch(
            settings_url,
            data=json.dumps({'muted': True}),
            content_type='application/json',
        )
        self.assertEqual(muted.status_code, 200)
        self.assertTrue(muted.json()['chat']['is_muted'])
        self.assertTrue(
            ChatParticipant.objects.get(
                conversation_id=conversation_id,
                user=self.alice,
            ).is_muted,
        )

        self.client.force_login(self.bob)
        self.assertFalse(self.client.get(settings_url).json()['chat']['is_muted'])
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(settings_url).status_code, 403)
        self.assertEqual(
            self.client.patch(
                settings_url,
                data=json.dumps({'muted': True}),
                content_type='application/json',
            ).status_code,
            403,
        )

        self.client.force_login(self.alice)
        self.assertEqual(
            self.post_json(settings_url, {'participants': ['outsider']}).status_code,
            405,
        )

    def test_non_members_cannot_read_group_settings(self):
        created = self.post_json(
            self.chats_url,
            {
                'kind': 'group',
                'name': 'Private team',
                'participants': ['bob'],
            },
        )
        settings_url = reverse(
            'conversation_settings_api',
            args=[created.json()['conversation']['id']],
        )
        self.client.force_login(self.outsider)

        self.assertEqual(self.client.get(settings_url).status_code, 403)

    def test_chat_user_search_matches_at_username_and_excludes_inactive_and_self(self):
        alice2 = User.objects.create_user(username='alice2', password='test-password')
        Profile.objects.create(
            user=alice2,
            avatar_url='https://cdn.example.com/alice2.png',
        )
        User.objects.create_user(
            username='alice-inactive',
            password='test-password',
            is_active=False,
        )
        User.objects.create_user(username='xalice', password='test-password')

        response = self.client.get(
            reverse('chat_user_search_api'),
            {'q': '@ali'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [user['username'] for user in response.json()['users']],
            ['alice2'],
        )
        self.assertEqual(
            response.json()['users'][0]['avatar_url'],
            'https://cdn.example.com/alice2.png',
        )

    def test_chat_user_search_requires_authentication(self):
        self.client.logout()

        response = self.client.get(
            reverse('chat_user_search_api'),
            {'q': '@bob'},
        )

        self.assertEqual(response.status_code, 401)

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
                attachment_response = self.client.get(attachment_url)
                try:
                    self.assertEqual(attachment_response.status_code, 200)
                finally:
                    attachment_response.close()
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

    def test_senders_can_edit_and_unsend_messages_but_other_members_cannot(self):
        conversation = Conversation.objects.create(kind=Conversation.Kind.DIRECT)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=conversation, user=self.alice),
            ChatParticipant(conversation=conversation, user=self.bob),
        ])
        message = Message.objects.create(
            conversation=conversation,
            sender=self.alice,
            text='Original',
        )
        message_url = reverse(
            'message_detail_api',
            args=[conversation.pk, message.pk],
        )

        self.client.force_login(self.bob)
        self.assertEqual(
            self.client.patch(
                message_url,
                data=json.dumps({'text': 'Changed'}),
                content_type='application/json',
            ).status_code,
            403,
        )
        self.assertEqual(self.client.delete(message_url).status_code, 403)

        self.client.force_login(self.alice)
        edited = self.client.patch(
            message_url,
            data=json.dumps({'text': 'Updated'}),
            content_type='application/json',
        )
        self.assertEqual(edited.status_code, 200)
        message.refresh_from_db()
        self.assertEqual(message.text, 'Updated')
        self.assertIsNotNone(message.edited_at)
        self.assertEqual(self.client.delete(message_url).status_code, 200)
        self.assertFalse(Message.objects.filter(pk=message.pk).exists())

    def test_replies_reactions_and_delete_for_self(self):
        conversation = Conversation.objects.create(kind=Conversation.Kind.DIRECT)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=conversation, user=self.alice),
            ChatParticipant(conversation=conversation, user=self.bob),
        ])
        original = Message.objects.create(
            conversation=conversation,
            sender=self.alice,
            text='Original message',
        )
        messages_url = reverse(
            'conversation_messages_api',
            args=[conversation.pk],
        )
        reply_response = self.post_json(
            messages_url,
            {'text': 'Reply', 'reply_to': original.pk},
        )
        self.assertEqual(reply_response.status_code, 201)
        self.assertEqual(
            reply_response.json()['message']['reply_to']['id'],
            original.pk,
        )

        self.client.force_login(self.bob)
        reaction_url = reverse(
            'message_reactions_api',
            args=[conversation.pk, original.pk],
        )
        reaction = self.post_json(
            reaction_url,
            {'emoji': '👍', 'reacted': True},
        )
        self.assertEqual(reaction.status_code, 200)
        self.assertEqual(reaction.json()['message']['reactions'][0]['count'], 1)
        self.assertTrue(
            reaction.json()['message']['reactions'][0]['reacted_by_viewer'],
        )
        removed_reaction = self.post_json(
            reaction_url,
            {'emoji': '👍', 'reacted': False},
        )
        self.assertEqual(
            removed_reaction.json()['message']['reactions'],
            [],
        )
        hidden = self.client.post(
            reverse('hide_message_api', args=[conversation.pk, original.pk]),
        )
        self.assertEqual(hidden.status_code, 200)
        visible_messages = self.client.get(messages_url).json()['messages']
        self.assertNotIn(original.pk, [message['id'] for message in visible_messages])
        self.assertIsNone(visible_messages[0]['reply_to'])

    def test_gif_messages_and_forwarding_preserve_message_content(self):
        source = Conversation.objects.create(kind=Conversation.Kind.DIRECT)
        target = Conversation.objects.create(kind=Conversation.Kind.DIRECT)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=source, user=self.alice),
            ChatParticipant(conversation=source, user=self.bob),
            ChatParticipant(conversation=target, user=self.alice),
            ChatParticipant(conversation=target, user=self.outsider),
        ])
        gif_url = 'https://media1.giphy.com/media/example/giphy.gif'
        sent = self.post_json(
            reverse('conversation_messages_api', args=[source.pk]),
            {'text': '', 'gif_url': gif_url},
        )
        self.assertEqual(sent.status_code, 201)
        message_id = sent.json()['message']['id']
        rejected_gif = self.post_json(
            reverse('conversation_messages_api', args=[source.pk]),
            {'text': '', 'gif_url': 'https://example.com/unsafe.gif'},
        )
        self.assertEqual(rejected_gif.status_code, 400)

        forwarded = self.post_json(
            reverse(
                'forward_message_api',
                args=[source.pk, message_id],
            ),
            {'conversation_id': target.pk},
        )
        self.assertEqual(forwarded.status_code, 201)
        self.assertEqual(forwarded.json()['message']['gif_url'], gif_url)
        self.assertEqual(forwarded.json()['message']['forwarded_from'], 'alice')

    @override_settings(GIPHY_API_KEY='')
    def test_gif_search_requires_a_server_api_key(self):
        response = self.client.get(
            reverse('giphy_gifs_api'),
            {'q': 'happy'},
        )
        self.assertEqual(response.status_code, 503)

    @override_settings(GIPHY_API_KEY='test-key')
    @patch('apps.chat.api.urlopen')
    def test_gif_search_returns_only_giphy_gif_media(self, urlopen_mock):
        response_body = {
            'data': [
                {
                    'id': 'giphy-1',
                    'title': 'Celebration',
                    'images': {
                        'fixed_height': {
                            'url': 'https://media1.giphy.com/media/abc/giphy.gif',
                        },
                        'fixed_height_small': {
                            'url': 'https://media1.giphy.com/media/abc/200w.gif',
                        },
                    },
                },
                {
                    'id': 'untrusted',
                    'images': {
                        'fixed_height': {'url': 'https://example.com/unsafe.gif'},
                        'fixed_height_small': {'url': 'https://example.com/unsafe.gif'},
                    },
                },
            ],
        }
        urlopen_mock.return_value.__enter__.return_value.read.return_value = (
            json.dumps(response_body).encode()
        )

        response = self.client.get(reverse('giphy_gifs_api'), {'q': 'celebration'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()['gifs']), 1)
        self.assertEqual(response.json()['gifs'][0]['title'], 'Celebration')

    @patch('SocialNet.secret_store._dpapi_transform', side_effect=lambda data, _: data)
    def test_encrypted_secret_helpers_use_dpapi_transform(self, transform_mock):
        encrypted = encrypt_secret('  api-key  ')

        self.assertEqual(encrypted, b'api-key')
        self.assertEqual(decrypt_secret(encrypted), 'api-key')
        self.assertEqual(transform_mock.call_count, 2)

    def test_load_secret_returns_empty_when_secret_file_is_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(
                load_secret(f'{directory}/missing.dpapi'),
                '',
            )

    @patch('SocialNet.secret_store.decrypt_secret', return_value='decrypted-key')
    def test_load_secret_decrypts_the_existing_file(self, decrypt_mock):
        with tempfile.TemporaryDirectory() as directory:
            secret_path = f'{directory}/giphy_api_key.dpapi'
            with open(secret_path, 'wb') as secret_file:
                secret_file.write(b'encrypted-key')

            self.assertEqual(load_secret(secret_path), 'decrypted-key')

            decrypt_mock.assert_called_once_with(b'encrypted-key')

    @skipUnless(os.name == 'nt', 'The key setup command uses Windows DPAPI.')
    @patch('apps.chat.management.commands.configure_giphy_key.encrypt_secret')
    @patch('apps.chat.management.commands.configure_giphy_key.getpass.getpass')
    def test_configure_giphy_key_saves_ciphertext_only(
        self,
        getpass_mock,
        encrypt_mock,
    ):
        getpass_mock.return_value = 'private-api-key'
        encrypt_mock.return_value = b'encrypted-key'
        with tempfile.TemporaryDirectory() as directory:
            key_file = f'{directory}/giphy_api_key.dpapi'
            output = StringIO()
            with override_settings(GIPHY_KEY_FILE=key_file):
                call_command(
                    'configure_giphy_key',
                    stdout=output,
                )

            with open(key_file, 'rb') as encrypted_file:
                self.assertEqual(encrypted_file.read(), b'encrypted-key')
            self.assertNotIn('private-api-key', output.getvalue())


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
        action_payload = {'type': 'message_deleted', 'message_id': 1}
        await get_channel_layer().group_send(
            f'chat_{self.conversation.pk}',
            {'type': 'chat_event', 'payload': action_payload},
        )
        self.assertEqual(
            await communicator.receive_json_from(),
            action_payload,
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
