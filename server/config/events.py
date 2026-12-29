import asyncio
from secrets import token_urlsafe

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.layers import get_channel_layer
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from accounts.models import Login
from accounts import presence as live_presence


def notify(users, kind, data):
    recipients = set(users)
    def send():
        broadcast = async_to_sync(get_channel_layer().group_send)
        for uid in recipients:
            broadcast(f'user.{uid}', {'type': 'deliver', 'payload': {'type': kind, 'data': data}})
    transaction.on_commit(send, robust=True)


def notify_all(kind, data):
    def send():
        async_to_sync(get_channel_layer().group_send)('broadcast', {'type': 'deliver', 'payload': {'type': kind, 'data': data}})
    transaction.on_commit(send, robust=True)


def revoke(sid):
    async_to_sync(get_channel_layer().group_send)(f'login.{sid}', {'type': 'revoked'})


@api_view(['POST'])
def ticket(request):
    value = token_urlsafe(32)
    cache.set('ticket:'+value, (request.user.pk, request.auth['sid']), 30)
    return Response({'ticket': value})


class Realtime(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.groups = []
        await self.accept()
        self.timer = asyncio.get_running_loop().call_later(8, self.timeout)

    def timeout(self):
        asyncio.create_task(self.close(code=4408))

    @database_sync_to_async
    def valid(self):
        return Login.objects.filter(pk=self.sid, user_id=self.uid, user__is_active=True, expires__gt=timezone.now()).exists()

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict):
            return await self.close(code=4400)
        if not self.groups:
            key = 'ticket:' + str(content.get('ticket',''))[:64]
            pair = cache.get(key)
            if not pair or not cache.delete(key):
                return await self.close(code=4401)
            self.uid, self.sid = pair
            if not await self.valid():
                return await self.close(code=4401)
            self.groups = [f'user.{self.uid}', f'login.{self.sid}', 'broadcast']
            for group in self.groups:
                await self.channel_layer.group_add(group, self.channel_name)
            await self.send_json({'type':'hello'})
            await database_sync_to_async(live_presence.enter)(self.uid, self.channel_name)
        elif content.get('type') == 'ping' and await self.valid():
            await self.send_json({'type':'pong'})
        else:
            return await self.close(code=4401)
        self.timer.cancel()
        self.timer = asyncio.get_running_loop().call_later(45, self.timeout)

    async def deliver(self, event):
        await self.send_json(event['payload'])

    async def revoked(self, event):
        await self.close(code=4401)

    async def disconnect(self, code):
        self.timer.cancel()
        if self.groups:
            await database_sync_to_async(live_presence.leave)(self.uid, self.channel_name)
