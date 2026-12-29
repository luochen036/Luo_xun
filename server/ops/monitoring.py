"""Real, local runtime samples for the administrator dashboard (single process)."""
import os
import platform
import shutil
import subprocess
import threading
import time
from collections import deque
from datetime import datetime, timezone as dt_timezone

import django
import psutil
from django.conf import settings
from django.db import connection

STARTED = time.monotonic()
STARTED_AT = datetime.now(dt_timezone.utc)
_HISTORY = deque(maxlen=60)
_STATE = {'objects_at': 0.0, 'objects_bytes': 0, 'objects_files': 0,
          'db_version': '', 'db_version_at': 0.0, 'commit': None}


class RequestStats:
    def __init__(self):
        self._lock = threading.Lock()
        self.total = 0
        self.errors = 0
        self.durations = deque(maxlen=400)
        self.stamps = deque()

    def record(self, status, ms):
        now = time.monotonic()
        with self._lock:
            self.total += 1
            if status >= 500:
                self.errors += 1
            self.durations.append(ms)
            self.stamps.append(now)
            while self.stamps and now - self.stamps[0] > 60:
                self.stamps.popleft()

    def snapshot(self):
        now = time.monotonic()
        with self._lock:
            while self.stamps and now - self.stamps[0] > 60:
                self.stamps.popleft()
            return {
                'total': self.total,
                'errors': self.errors,
                'per_minute': len(self.stamps),
                'avg_ms': round(sum(self.durations) / len(self.durations), 1) if self.durations else 0.0,
            }

    def reset(self):
        with self._lock:
            self.total = 0
            self.errors = 0
            self.durations.clear()
            self.stamps.clear()


requests = RequestStats()


class RequestStatsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.perf_counter()
        status = 599
        try:
            response = self.get_response(request)
            status = response.status_code
            return response
        finally:
            if request.path.startswith('/api/'):
                requests.record(status, (time.perf_counter() - start) * 1000)


def _dir_stats(root, cache_seconds=15):
    path = str(root)
    now = time.monotonic()
    if _STATE['objects_at'] and now - _STATE['objects_at'] < cache_seconds:
        return _STATE['objects_files'], _STATE['objects_bytes']
    files = 0
    size = 0
    if os.path.isdir(path):
        for base, _dirs, names in os.walk(path, onerror=lambda _e: None):
            for name in names:
                try:
                    size += os.path.getsize(os.path.join(base, name))
                    files += 1
                except OSError:
                    pass
    _STATE.update(objects_at=now, objects_files=files, objects_bytes=size)
    return files, size


def _git_commit():
    if _STATE['commit'] is None:
        try:
            result = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=str(settings.ROOT),
                                    capture_output=True, text=True, timeout=3)
            _STATE['commit'] = result.stdout.strip() if result.returncode == 0 else 'unknown'
        except Exception:
            _STATE['commit'] = 'unknown'
    return _STATE['commit']


def _db_version(conn):
    now = time.monotonic()
    if _STATE['db_version'] and now - _STATE['db_version_at'] < 60:
        return _STATE['db_version']
    try:
        if conn.vendor == 'mysql':
            raw = conn.mysql_version
            version = 'MySQL ' + ('.'.join(map(str, raw)) if isinstance(raw, tuple) else str(raw))
        elif conn.vendor == 'sqlite':
            import sqlite3
            version = f'SQLite {sqlite3.sqlite_version}'
        else:
            version = conn.vendor
    except Exception:
        version = conn.vendor
    _STATE.update(db_version=version, db_version_at=now)
    return version


def _database():
    conn = connection
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT 1')
            cur.fetchone()
        started = time.perf_counter()
        with conn.cursor() as cur:
            cur.execute('SELECT 1')
            cur.fetchone()
        latency = round((time.perf_counter() - started) * 1000, 2)
        version = _db_version(conn)
        return {'ok': True, 'vendor': conn.vendor, 'version': version, 'latency_ms': latency}
    except Exception as exc:
        try:
            conn.close()
        except Exception:
            pass
        return {'ok': False, 'vendor': getattr(conn, 'vendor', 'unknown'), 'version': '', 'latency_ms': None,
                'error': type(exc).__name__}


def _counts():
    from django.contrib.auth import get_user_model
    from django.db.models import Sum
    from django.utils import timezone
    from chat.models import Conversation, Message
    from collab.models import Document, Resource, Sheet, Space
    from files.models import FileObject, Transfer

    today = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        'users': get_user_model().objects.count(),
        'messages': Message.objects.count(),
        'messages_today': Message.objects.filter(created_at__gte=today).count(),
        'groups': Conversation.objects.filter(type='group').count(),
        'files': FileObject.objects.filter(state='ready').count(),
        'storage_bytes': FileObject.objects.filter(state='ready').aggregate(total=Sum('size'))['total'] or 0,
        'transfers': Transfer.objects.count(),
        'transfers_completed': Transfer.objects.filter(status='completed').count(),
        'spaces': Space.objects.count(),
        'sheets': Sheet.objects.count(),
        'documents': Document.objects.count(),
        'resources': Resource.objects.count(),
    }


def _online():
    from accounts.presence import counts
    return counts()


def collect(record=False, include_history=False):
    now = datetime.now(dt_timezone.utc)
    memory = psutil.virtual_memory()
    process = psutil.Process()
    try:
        disk = shutil.disk_usage(str(settings.ROOT))
        disk_info = {'total': disk.total, 'used': disk.used, 'free': disk.free,
                     'percent': round(disk.used / disk.total * 100, 1) if disk.total else 0}
    except OSError:
        disk_info = {'total': 0, 'used': 0, 'free': 0, 'percent': 0}
    files, obj_bytes = _dir_stats(settings.MEDIA_ROOT)
    database = _database()
    counts = {}
    if database['ok']:
        try:
            counts = _counts()
        except Exception as exc:
            database['ok'] = False
            database['error'] = type(exc).__name__
    online = _online()
    req = requests.snapshot()
    try:
        cpu = round(psutil.cpu_percent(interval=None), 1)
    except Exception:
        cpu = 0.0
    data = {
        'timestamp': now.isoformat(),
        'epoch_ms': int(now.timestamp() * 1000),
        'system': {
            'cpu_percent': cpu,
            'cores': psutil.cpu_count() or 1,
            'memory_percent': round(memory.percent, 1),
            'memory_total': memory.total,
            'memory_used': memory.used,
            'process_rss': process.memory_info().rss,
            'process_threads': process.num_threads(),
            'uptime_seconds': int(time.monotonic() - STARTED),
            'platform': platform.system() + ' ' + platform.release(),
        },
        'disk': disk_info,
        'objects': {'files': files, 'bytes': obj_bytes},
        'database': database,
        'counts': counts,
        'online': online,
        'requests': req,
        'app': {
            'python': platform.python_version(),
            'django': django.get_version(),
            'commit': _git_commit(),
            'started_at': STARTED_AT.isoformat(),
            'worker': '单进程 ASGI / 内存通道层',
        },
    }
    point = {
        't': data['epoch_ms'],
        'cpu': cpu,
        'memory': data['system']['memory_percent'],
        'disk': disk_info['percent'],
        'online': online['online_users'],
        'db_ms': database['latency_ms'] or 0,
        'requests': req['per_minute'],
    }
    if record:
        _HISTORY.append(point)
    if include_history:
        data['history'] = list(_HISTORY)
    return data
