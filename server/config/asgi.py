import os

from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
http = get_asgi_application()
from django.urls import path
from .events import Realtime
from ops.consumers import AdminMonitor

application = ProtocolTypeRouter({
    'http': http,
    'websocket': URLRouter([path('ws/realtime', Realtime.as_asgi()), path('ws/admin', AdminMonitor.as_asgi())]),
})
