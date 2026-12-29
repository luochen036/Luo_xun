"""Validated, database-backed system settings applied by the running services."""
from copy import deepcopy

from django.db import transaction

from .models import OpsAudit, SystemSetting

DEFAULTS = {
    'site_name': '洛讯',
    'announcement': '',
    'registration_enabled': True,
    'max_upload_mb': 512,
}


def _clean(key, value):
    if key == 'site_name':
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 30:
            raise ValueError('站点名称需为 1–30 个字符')
        return value.strip()
    if key == 'announcement':
        if not isinstance(value, str) or len(value) > 300:
            raise ValueError('公告最多 300 个字符')
        return value.strip()
    if key == 'registration_enabled':
        if not isinstance(value, bool):
            raise ValueError('开放注册需为布尔值')
        return value
    if key == 'max_upload_mb':
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 512:
            raise ValueError('上传上限需为 1–512 之间的整数（MiB）')
        return value
    raise ValueError(f'未知设置项：{key}')


def get_settings():
    result = deepcopy(DEFAULTS)
    for key, value in SystemSetting.objects.values_list('key', 'value'):
        if key in DEFAULTS:
            try:
                result[key] = _clean(key, value)
            except ValueError:
                continue
    return result


def get_setting(key):
    return get_settings()[key]


def public_config():
    values = get_settings()
    return {key: values[key] for key in ('site_name', 'announcement', 'registration_enabled', 'max_upload_mb')}


def update_settings(actor, changes):
    if not isinstance(changes, dict) or not changes or set(changes) - set(DEFAULTS):
        raise ValueError('请提交有效的设置项')
    cleaned = {key: _clean(key, value) for key, value in changes.items()}
    with transaction.atomic():
        old = get_settings()
        for key, value in cleaned.items():
            SystemSetting.objects.update_or_create(key=key, defaults={'value': value, 'updated_by': actor})
        diffs = {key: {'from': old[key], 'to': value} for key, value in cleaned.items() if old[key] != value}
        if diffs:
            OpsAudit.objects.create(actor=actor, actor_name=actor.username, action='settings.update', detail=diffs)
    return public_config(), diffs
