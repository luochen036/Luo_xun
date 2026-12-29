from threading import RLock

from django.db import transaction

from .models import UserPresence

# ponytail: one ASGI worker, as the in-memory channel layer already requires.
# Move connection registry to shared storage if this becomes multi-worker.
_lock = RLock()
_connections: dict[int, set[str]] = {}


def reset():
    with _lock:
        _connections.clear()


def preference(user_id):
    row = UserPresence.objects.filter(user_id=user_id).first()
    return (row.mode, row.text) if row else ('online', '')


def counts():
    with _lock:
        return {'online_users': sum(1 for channels in _connections.values() if channels),
                'ws_connections': sum(len(channels) for channels in _connections.values())}


def effective(user_id, connected=None):
    if connected is None:
        with _lock:
            connected = bool(_connections.get(user_id))
    mode, text = preference(user_id)
    if not connected:
        return {'status': 'offline', 'text': ''}
    return {'status': mode, 'text': text if mode == 'custom' else ''}


def _friend_ids(user_id):
    from chat.models import Friendship
    from django.db.models import Q

    pairs = Friendship.objects.filter(Q(user_low_id=user_id) | Q(user_high_id=user_id)).values_list(
        'user_low_id', 'user_high_id'
    )
    return [other for low, high in pairs for other in (low, high) if other != user_id]


def _announce(user_id):
    from config.events import notify

    notify([user_id, *_friend_ids(user_id)], 'presence.changed', {'user_id': user_id, **effective(user_id)})


def enter(user_id, channel):
    with _lock:
        channels = _connections.setdefault(user_id, set())
        first = not channels
        channels.add(channel)
        if first:
            _announce(user_id)


def leave(user_id, channel):
    with _lock:
        channels = _connections.get(user_id)
        if not channels or channel not in channels:
            return
        channels.remove(channel)
        if channels:
            return
        del _connections[user_id]
        _announce(user_id)


def set_status(user_id, mode, text):
    with transaction.atomic():
        UserPresence.objects.update_or_create(user_id=user_id, defaults={'mode': mode, 'text': text})
    with _lock:
        _announce(user_id)
    return mode, text
