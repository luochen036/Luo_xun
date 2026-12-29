import asyncio

from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.core.cache import cache
from django.utils import timezone

from accounts.models import Login
from . import monitoring

GROUP = 'ops.monitors'
_monitors = 0
_sampler = None


async def _ticker():
    from channels.layers import get_channel_layer
    layer = get_channel_layer()
    while True:
        await asyncio.sleep(2)
        try:
            data = await sync_to_async(monitoring.collect)(record=True)
            await layer.group_send(GROUP, {'type': 'monitor.sample', 'payload': data})
        except asyncio.CancelledError:
            raise
        except Exception:
            await asyncio.sleep(2)


class AdminMonitor(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.joined = False
        self.timer = None
        await self.accept()
        self.timer = asyncio.get_running_loop().call_later(8, self.close_now)

    def close_now(self):
        asyncio.create_task(self.close(code=4408))

    @database_sync_to_async
    def _valid(self, pk, sid):
        return Login.objects.filter(pk=sid, user_id=pk, user__is_staff=True, user__is_active=True,
                                    expires__gt=timezone.now()).exists()

    @database_sync_to_async
    def _sample(self):
        return monitoring.collect(record=True)

    async def receive_json(self, content, **kwargs):
        global _monitors, _sampler
        if not isinstance(content, dict):
            return await self.close(code=4400)
        if not self.joined:
            key = 'ops-ticket:' + str(content.get('ticket', ''))[:64]
            pair = cache.get(key)
            if not pair or not cache.delete(key) or not await self._valid(*pair):
                return await self.close(code=4401)
            self.joined = True
            await self.channel_layer.group_add(GROUP, self.channel_name)
            _monitors += 1
            if _sampler is None or _sampler.done():
                _sampler = asyncio.create_task(_ticker())
            await self.send_json({'type': 'admin.hello', 'data': await self._sample()})
        elif content.get('type') == 'ping':
            await self.send_json({'type': 'pong'})
        else:
            return await self.close(code=4401)
        if self.timer:
            self.timer.cancel()
        self.timer = asyncio.get_running_loop().call_later(45, self.close_now)

    async def monitor_sample(self, event):
        await self.send_json({'type': 'admin.metrics', 'data': event['payload']})

    async def disconnect(self, code):
        global _monitors, _sampler
        if self.timer:
            self.timer.cancel()
        if self.joined:
            self.joined = False
            await self.channel_layer.group_discard(GROUP, self.channel_name)
            _monitors = max(0, _monitors - 1)
            if _monitors == 0 and _sampler and not _sampler.done():
                _sampler.cancel()
                _sampler = None
