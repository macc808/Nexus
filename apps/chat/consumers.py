from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .models import ChatParticipant


class ChatConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope['user']
        if not user.is_authenticated or not await self.is_participant(
            self.scope['url_route']['kwargs']['conversation_id'],
            user.pk,
        ):
            await self.close(code=4403)
            return

        self.conversation_id = self.scope['url_route']['kwargs']['conversation_id']
        self.room_group_name = f'chat_{self.conversation_id}'
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, 'room_group_name'):
            await self.channel_layer.group_discard(
                self.room_group_name,
                self.channel_name,
            )

    async def receive_json(self, content, **kwargs):
        await self.close(code=4400)

    async def chat_message(self, event):
        await self.send_json({
            'type': 'message',
            'message': event['message'],
        })

    async def chat_event(self, event):
        await self.send_json(event['payload'])

    @database_sync_to_async
    def is_participant(self, conversation_id, user_id):
        return ChatParticipant.objects.filter(
            conversation_id=conversation_id,
            user_id=user_id,
        ).exists()
